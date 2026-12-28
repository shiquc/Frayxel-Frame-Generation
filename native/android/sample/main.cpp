// Small external consumer. Synchronous upload/readback is for offline checks only.
#include "host.h"
#include <fstream>
#include <cstdlib>

namespace {
std::vector<U> pairPixels;
void copyRow(U* dst, U w, U y, U id, U bytes, bool) {
    const size_t frame = pairPixels.size() / 2;
    std::memcpy(dst, pairPixels.data() + (id - 1) * frame + y * w, w * bytes);
}

struct Example : Host {
    Api api{sizeof(api)};
    Stream* stream = nullptr;
    VkBuffer readback{};
    VkDeviceMemory memoryOut{};
    ~Example() {
        if (d) vkDeviceWaitIdle(d);
        if (stream) api.destroy(stream);
        if (readback) vkDestroyBuffer(d,readback,nullptr);
        if (memoryOut) vkFreeMemory(d,memoryOut,nullptr);
    }
    void expect(int rc, int wanted = FXRT_OK) {
        if (rc != wanted) {
            auto error = api.lastError ? api.lastError() : nullptr;
            throw std::runtime_error("Frayxel status " + std::to_string(rc) + " " + (error ? error : ""));
        }
    }
    void init(U width, U height, U variant, U adapter) {
        open(adapter);
        expect(fxGetRealtimeApiVulkan(FXRT_ABI_V2, &api));
        FxRtCaps info{sizeof(info)};
        expect(caps(api, &info));
        if (!(info.flags & FXRT_CAP_CACHED_FLOW)) throw std::runtime_error("Cached flow unavailable");
        FxRtConfig cfg{sizeof(cfg)};
        cfg.algorithm = FXRT_FLOW;
        // Keep the full-resolution path on devices without RG8 support.
        if (variant == FXRT_BALANCED && !(info.flags & FXRT_CAP_BALANCED)) {
            std::cerr << "Compact luminance unavailable; using full precision.\n";
            variant = FXRT_STANDARD;
        }
        std::cout << "preset=" << (variant == FXRT_BALANCED ? "balanced" :
                     variant == FXRT_PERFORMANCE ? "performance" : "full-precision") << '\n';
        cfg.shaderVariant = variant;
        if (variant == FXRT_PERFORMANCE) cfg.options |= FXRT_HALF_FLOW;
        expect(create(api, cfg, &stream));
        U support = 0;
        expect(api.queryFormat(stream,rgba,&support));
        if ((support & (FX_FORMAT_INPUT|FX_FORMAT_OUTPUT)) != (FX_FORMAT_INPUT|FX_FORMAT_OUTPUT))
            throw std::runtime_error("RGBA8 unavailable");
        resize(width,height,rgba);
        buffer(readback,memoryOut,w*h*4*FX_MAX_OUTPUTS,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    }
    // Slot 0 is reused only after the completion fence has retired.
    void finish() {
        submit(0);
        expect(api.submitted(stream,0,fence[0]));
        wait();
        expect(api.retire(stream,0));
    }
    void estimate(U id) {
        begin();
        fill(id,0,pairPixels.empty() ? fillRow : copyRow);
        auto in = input(id,0,0);
        FxRtResult r{sizeof(r)};
        expect(fxRecordFlowVulkan(stream,&in,&r), id == 1 ? FXRT_WARMUP : FXRT_OK);
        finish();
    }
    void compose(U rate, const std::string& path) {
        begin();
        U mask=(1u << (rate-1))-1;
        auto in=input(2,rate,mask);
        in.current=VK_NULL_HANDLE;
        in.timestampNs=0;
        FxRtResult r{sizeof(r)};
        expect(fxRecordComposeVulkan(stream,&in,nullptr,&r));
        if (r.previousId != 1 || r.currentId != 2 || r.validMask != mask)
            throw std::runtime_error("Unexpected composition result");
        const size_t bytes=size_t(w)*h*4;
        for(U i=0;i<rate-1;i++){
            VkBufferImageCopy copy{};
            copy.bufferOffset=bytes*i;
            copy.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
            copy.imageExtent={w,h,1};
            barrier(i+2,VK_IMAGE_LAYOUT_GENERAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                    compute,transfer,VK_ACCESS_SHADER_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT);
            vkCmdCopyImageToBuffer(cmd,image[i+2],VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,readback,1,&copy);
        }
        VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        b.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        b.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,transfer,VK_PIPELINE_STAGE_HOST_BIT,0,1,&b,0,nullptr,0,nullptr);
        finish();
        void *ptr = nullptr;
        check(vkMapMemory(d,memoryOut,0,VK_WHOLE_SIZE,0,&ptr));
        std::ofstream file(path,std::ios::binary);
        file.write(static_cast<char*>(ptr),bytes*(rate-1));
        vkUnmapMemory(d,memoryOut);
        if (!file.flush()) throw std::runtime_error("Failed writing " + path);
        std::cout<<"rate="<<rate<<" mask="<<mask<<" imageBytes="<<api.imageBytes(stream)<<"\n";
    }
};
} // namespace

int main(int argc,char** argv) try {
    if(argc!=1 && argc!=6 && argc!=7) throw std::runtime_error(
        "usage: fx_pair [width height balanced|performance inputs.rgba output_prefix [adapter]]");
    const unsigned long width=argc==1 ? 320 : std::stoul(argv[1]);
    const unsigned long height=argc==1 ? 180 : std::stoul(argv[2]);
    // Cap staging memory in this sample only.
    if(width<32 || height<32 || width>4096 || height>4096 || width*height>4096*2160)
        throw std::runtime_error("Invalid sample dimensions");
    std::string preset=argc==1 ? "balanced" : argv[3];
    U variant;
    // Old command lines and the cross-platform reference test still need this entry.
    if (preset=="standard") variant=FXRT_STANDARD;
    else if (preset=="balanced") variant=FXRT_BALANCED;
    else if (preset=="performance") variant=FXRT_PERFORMANCE;
    else throw std::runtime_error("Unknown preset");
    if(argc!=1) {
        pairPixels.resize(width*height*2);
        std::ifstream file(argv[4],std::ios::binary);
        if(!file.read(reinterpret_cast<char*>(pairPixels.data()),pairPixels.size()*4) ||
           file.peek()!=std::ifstream::traits_type::eof()) throw std::runtime_error("Expected two RGBA8 frames");
    }
    Example sample;
    sample.init(U(width),U(height),variant,argc==7 ? U(std::stoul(argv[6])) : 0);
    sample.estimate(1);
    sample.estimate(2);
    std::string prefix=argc==1 ? "generated" : argv[5];
    for (U rate=2;rate<=6;rate++) sample.compose(rate,prefix+std::to_string(rate)+".rgba");
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}

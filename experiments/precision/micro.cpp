#include "probe.h"

// Four matching kernels share one device-local input. Keep all transfers
// outside the timestamps and read each kernel's last result separately.
int main(int argc, char** argv) try {
    if (argc != 2) return 2;
    Probe p;
    p.open(std::stoul(argv[1]));
    auto d = p.d;
    auto cmd = p.cmd;
    constexpr U input = 1920*1080*4, output = 480*270*4, runs = 40;
    const char* names[]{"fp32", "fp16", "int32", "int8"};
    p.buffer(p.upload, input, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, read("pair.bin", input).data());
    p.buffer(p.readback, 4*output, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    Buffer local;
    VkBufferCreateInfo buf{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    buf.size = input+4*output;
    buf.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT |
                VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    check(vkCreateBuffer(d, &buf, nullptr, &local.handle));
    VkMemoryRequirements req{};
    vkGetBufferMemoryRequirements(d, local.handle, &req);
    p.allocate(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, local.memory);
    check(vkBindBufferMemory(d, local.handle, local.memory, 0));

    VkDescriptorSetLayoutBinding bindings[2]{};
    for (U i = 0; i < 2; ++i)
        bindings[i] = {i, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo lc{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    lc.bindingCount = 2;
    lc.pBindings = bindings;
    VkDescriptorSetLayout layout{};
    check(vkCreateDescriptorSetLayout(d, &lc, nullptr, &layout));
    VkPipelineLayoutCreateInfo pc{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    pc.setLayoutCount = 1;
    pc.pSetLayouts = &layout;
    VkPipelineLayout pipelineLayout{};
    check(vkCreatePipelineLayout(d, &pc, nullptr, &pipelineLayout));
    VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8};
    VkDescriptorPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    poolInfo.maxSets = 4;
    poolInfo.poolSizeCount = 1;
    poolInfo.pPoolSizes = &size;
    VkDescriptorPool pool{};
    check(vkCreateDescriptorPool(d, &poolInfo, nullptr, &pool));
    VkPipeline pipeline[4]{};
    VkDescriptorSet sets[4]{};
    for (U i = 0; i < 4; ++i) {
        VkDescriptorSetAllocateInfo alloc{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        alloc.descriptorPool = pool;
        alloc.descriptorSetCount = 1;
        alloc.pSetLayouts = &layout;
        check(vkAllocateDescriptorSets(d, &alloc, sets+i));
        VkDescriptorBufferInfo infos[]{{local.handle, 0, input}, {local.handle, input+i*output, output}};
        VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
        w.dstSet = sets[i];
        w.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        w.descriptorCount = 2;
        w.pBufferInfo = infos;
        vkUpdateDescriptorSets(d, 1, &w, 0, nullptr);
        auto bytes = read(std::string(names[i])+".spv");
        VkShaderModuleCreateInfo mc{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        mc.codeSize = bytes.size();
        mc.pCode = reinterpret_cast<const U*>(bytes.data());
        VkShaderModule shader{};
        check(vkCreateShaderModule(d, &mc, nullptr, &shader));
        VkComputePipelineCreateInfo pi{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        pi.layout = pipelineLayout;
        pi.stage = {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, nullptr, 0,
                    VK_SHADER_STAGE_COMPUTE_BIT, shader, "main"};
        check(vkCreateComputePipelines(d, nullptr, 1, &pi, nullptr, pipeline+i));
        vkDestroyShaderModule(d, shader, nullptr);
    }
    VkQueryPoolCreateInfo qc{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
    qc.queryType = VK_QUERY_TYPE_TIMESTAMP;
    qc.queryCount = 4*runs+1;
    check(vkCreateQueryPool(d, &qc, nullptr, &p.queries));
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    check(vkBeginCommandBuffer(cmd, &begin));
    vkCmdResetQueryPool(cmd, p.queries, 0, qc.queryCount);
    VkBufferCopy copy{0, 0, input};
    vkCmdCopyBuffer(cmd, p.upload.handle, local.handle, 1, &copy);
    auto barrier = [&](VkAccessFlags src, VkAccessFlags dst) {
        VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                             0, 1, &b, 0, nullptr, 0, nullptr);
    };
    barrier(VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
    vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, p.queries, 0);
    U order[4*runs]{};
    for (U j = 0; j < 4*runs; ++j) {
        U i = order[j] = (j/4 + (j/16%2 ? 3 : 1)*(j%4))%4;
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline[i]);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipelineLayout, 0, 1, sets+i, 0, nullptr);
        vkCmdDispatch(cmd, 60, 34, 1);
        barrier(VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_READ_BIT);
        vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, p.queries, j+1);
    }
    copy = {input, 0, 4*output};
    vkCmdCopyBuffer(cmd, local.handle, p.readback.handle, 1, &copy);
    barrier(VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_HOST_READ_BIT);
    check(vkEndCommandBuffer(cmd));
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &cmd;
    check(vkQueueSubmit(p.queue, 1, &submit, VK_NULL_HANDLE));
    check(vkQueueWaitIdle(p.queue));
    uint64_t stamps[4*runs+1]{};
    check(vkGetQueryPoolResults(d, p.queries, 0, qc.queryCount, sizeof(stamps), stamps,
                                sizeof(uint64_t), VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
    for (U j = 32; j < 4*runs; ++j) {
        auto ticks = (stamps[j+1]-stamps[j]) & (~uint64_t(0) >> (64-p.validBits));
        if (!ticks) throw std::runtime_error("Invalid GPU timing");
        std::cout << names[order[j]] << ',' << j/4-8 << ',' << ticks*p.period/1e6 << '\n';
    }
    void* ptr{};
    check(vkMapMemory(d, p.readback.memory, 0, 4*output, 0, &ptr));
    for (U i = 0; i < 4; ++i) {
        std::ofstream file(std::string(names[i])+".bin", std::ios::binary);
        file.write(static_cast<char*>(ptr)+i*output, output);
        if (!file) throw std::runtime_error("Readback save failed");
        vkDestroyPipeline(d, pipeline[i], nullptr);
    }
    vkUnmapMemory(d, p.readback.memory);
    vkDestroyDescriptorPool(d, pool, nullptr);
    vkDestroyPipelineLayout(d, pipelineLayout, nullptr);
    vkDestroyDescriptorSetLayout(d, layout, nullptr);
    vkDestroyBuffer(d, local.handle, nullptr);
    vkFreeMemory(d, local.memory, nullptr);
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}

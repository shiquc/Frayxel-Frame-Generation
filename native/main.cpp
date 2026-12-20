#include "frayxel.h"

#include <windows.h>
#include <wincodec.h>
#include <winrt/Windows.Data.Json.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>

namespace fs = std::filesystem;
using winrt::check_hresult;
using winrt::com_ptr;

namespace {
struct Image {
    UINT width = 0;
    UINT height = 0;
    std::vector<uint8_t> rgba;
};

Image readImage(IWICImagingFactory* factory, const fs::path& path) {
    com_ptr<IWICBitmapDecoder> decoder;
    check_hresult(factory->CreateDecoderFromFilename(path.c_str(), nullptr, GENERIC_READ,
                                                     WICDecodeMetadataCacheOnLoad, decoder.put()));
    com_ptr<IWICBitmapFrameDecode> frame;
    check_hresult(decoder->GetFrame(0, frame.put()));
    Image image;
    check_hresult(frame->GetSize(&image.width, &image.height));
    if (image.width < 32 || image.height < 32 || image.width > 16384 || image.height > 16384)
        throw std::invalid_argument("Image dimensions must be 32 to 16384");
    com_ptr<IWICFormatConverter> converter;
    check_hresult(factory->CreateFormatConverter(converter.put()));
    check_hresult(converter->Initialize(frame.get(), GUID_WICPixelFormat32bppRGBA,
        WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom));
    image.rgba.resize(size_t(image.width) * image.height * 4);
    check_hresult(converter->CopyPixels(nullptr, image.width * 4, UINT(image.rgba.size()),
                                        image.rgba.data()));
    return image;
}

void writePng(IWICImagingFactory* factory, const fs::path& path, UINT width, UINT height, const uint8_t* rgba) {
    if (path.has_parent_path()) fs::create_directories(path.parent_path());
    com_ptr<IWICStream> stream;
    check_hresult(factory->CreateStream(stream.put()));
    check_hresult(stream->InitializeFromFilename(path.c_str(), GENERIC_WRITE));
    com_ptr<IWICBitmapEncoder> encoder;
    check_hresult(factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, encoder.put()));
    check_hresult(encoder->Initialize(stream.get(), WICBitmapEncoderNoCache));
    com_ptr<IWICBitmapFrameEncode> frame;
    check_hresult(encoder->CreateNewFrame(frame.put(), nullptr));
    check_hresult(frame->Initialize(nullptr));
    check_hresult(frame->SetSize(width, height));
    WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
    check_hresult(frame->SetPixelFormat(&format));
    if (format != GUID_WICPixelFormat24bppBGR) throw std::runtime_error("Unsupported PNG encoder");
    std::vector<uint8_t> row(width * 3);
    for (UINT y = 0; y < height; ++y) {
        auto source = rgba + size_t(y) * width * 4;
        for (UINT x = 0; x < width; ++x) {
            row[x * 3] = source[x * 4 + 2];
            row[x * 3 + 1] = source[x * 4 + 1];
            row[x * 3 + 2] = source[x * 4];
        }
        check_hresult(frame->WritePixels(1, UINT(row.size()), UINT(row.size()), row.data()));
    }
    check_hresult(frame->Commit());
    check_hresult(encoder->Commit());
}

std::array<float, 121> readModel(const fs::path& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("Cannot read model JSON");
    std::string text(std::istreambuf_iterator<char>{file}, {});
    auto root = winrt::Windows::Data::Json::JsonObject::Parse(winrt::to_hstring(text));
    if (root.GetNamedString(L"schema") != L"frayxel-dis-midpoint-v1")
        throw std::invalid_argument("Incompatible model schema");
    auto weights = root.GetNamedObject(L"weights");
    std::array<float, 121> result{};
    size_t position = 0;
    auto append = [&](const winrt::Windows::Data::Json::JsonArray& array, UINT length) {
        if (array.Size() != length) throw std::invalid_argument("Invalid weight count");
        for (UINT i = 0; i < length; ++i)
            result.at(position++) = static_cast<float>(array.GetNumberAt(i));
    };
    auto rows = weights.GetNamedArray(L"w");
    if (rows.Size() != 8) throw std::invalid_argument("Expected eight feature rows");
    for (UINT row = 0; row < 8; ++row) append(rows.GetArrayAt(row), 12);
    append(weights.GetNamedArray(L"b"), 12);
    append(weights.GetNamedArray(L"out"), 12);
    append(weights.GetNamedArray(L"bias"), 1);
    return result;
}

int process(wchar_t** args, int argc) {
    const fs::path a = args[1], b = args[2], output = args[3];
    if (_wcsicmp(output.extension().c_str(), L".png") != 0)
        throw std::invalid_argument("Use a .png output path");
    std::wstring exe(32768, L'\0');
    DWORD length = GetModuleFileNameW(nullptr, exe.data(), DWORD(exe.size()));
    if (!length || length >= exe.size()) throw std::runtime_error("Cannot locate executable");
    exe.resize(length);
    auto folder = fs::path(exe).parent_path();
    bool performance = false, flowOnly = false, pixelArt = false, wideMotion = false, halfFlow = false;
    UINT multiplier = 0;
    int lumaMode = FX_LUMA_FLOAT16;
    fs::path modelPath;
    for (int i = 4; i < argc; ++i) {
        const std::wstring arg(args[i]);
        if (arg == L"--multiplier" && !multiplier && i + 1 < argc) {
            const std::wstring number(args[++i]);
            if (number.size() != 1 || number[0] < L'2' || number[0] > L'6')
                throw std::invalid_argument("Use --multiplier 2 through 6");
            multiplier = number[0] - L'0';
        }
        else if (arg == L"--half-flow" && !halfFlow) halfFlow = true;
        else if (arg == L"--wide-motion" && !wideMotion) wideMotion = true;
        else if (arg == L"--pixel-art" && !pixelArt) pixelArt = true;
        else if (arg == L"--performance" && !performance) performance = true;
        else if (arg == L"--luma8" && lumaMode == FX_LUMA_FLOAT16) lumaMode = FX_LUMA_UNORM8;
        else if (arg == L"--luma-mixed" && lumaMode == FX_LUMA_FLOAT16) lumaMode = FX_LUMA_MIXED;
        else if (arg == L"--flow-only" && !flowOnly && modelPath.empty()) flowOnly = true;
        else if (arg.rfind(L"--", 0) != 0 && !flowOnly && modelPath.empty()) modelPath = arg;
        else throw std::invalid_argument("Invalid or duplicate interpolation option");
    }
    if (pixelArt || wideMotion || halfFlow) {
        if (!modelPath.empty()) throw std::invalid_argument("Motion options require pure flow");
        flowOnly = true;
    }
    if (multiplier) {
        if (!modelPath.empty()) throw std::invalid_argument("--multiplier requires pure flow");
        flowOnly = true;
    } else {
        multiplier = 2;
    }
    std::vector<fs::path> paths;
    for (UINT i = 1; i < multiplier; ++i) {
        auto path = output;
        if (multiplier > 2)
            path = output.parent_path() / (output.stem().wstring() + L"-" + std::to_wstring(i) + L".png");
        if (fs::exists(path) && (fs::is_directory(path) || fs::equivalent(path, a) || fs::equivalent(path, b)))
            throw std::invalid_argument("Expected output files distinct from both inputs");
        paths.push_back(path);
    }
    std::array<float, 121> model{};
    if (!flowOnly) model = readModel(modelPath.empty() ? folder / "motion.json" : modelPath);
    auto factory = winrt::create_instance<IWICImagingFactory>(CLSID_WICImagingFactory);
    auto left = readImage(factory.get(), a);
    auto right = readImage(factory.get(), b);
    if (left.width != right.width || left.height != right.height)
        throw std::invalid_argument("Input sizes differ");
    auto shader = folder / (performance ? "midpoint-performance.hlsl" : "midpoint.hlsl");
    const auto* builtin = performance ? FX_SHADER_PERFORMANCE : FX_SHADER_STANDARD;
    const auto* source = fs::exists(shader) ? shader.c_str() : builtin;
    std::unique_ptr<FxContext, decltype(&fxDestroy)> gpu(fxCreate(source, -1), fxDestroy);
    if (!gpu) throw std::runtime_error(fxLastError());
    if (fxSetLumaMode(gpu.get(), lumaMode)) throw std::runtime_error(fxLastError());
    if (halfFlow && fxSetHalfFlow(gpu.get(), 1)) throw std::runtime_error(fxLastError());
    if (wideMotion && fxSetWideMotion(gpu.get(), 1)) throw std::runtime_error(fxLastError());
    if (pixelArt && fxSetPixelArt(gpu.get(), 1)) throw std::runtime_error(fxLastError());
    FxTiming time{};
    std::vector<uint8_t> batch(left.rgba.size() * paths.size());
    const int status = flowOnly
        ? fxInterpolate(gpu.get(), left.width, left.height, left.rgba.data(), right.rgba.data(),
                        multiplier, batch.data(), batch.size(), &time)
        : fxMidpoint(gpu.get(), left.width, left.height, left.rgba.data(), right.rgba.data(),
                     model.data(), batch.data(), &time);
    if (status) throw std::runtime_error(fxLastError());
    for (size_t i = 0; i < paths.size(); ++i) {
        auto temporary = paths[i];
        temporary += L"." + std::to_wstring(GetCurrentProcessId()) + L".tmp";
        try {
            writePng(factory.get(), temporary, left.width, left.height, batch.data() + i * left.rgba.size());
            fs::rename(temporary, paths[i]);
        } catch (...) {
            std::error_code ignored;
            fs::remove(temporary, ignored);
            throw;
        }
    }
    std::wcout << fxAdapter(gpu.get()) << L"  " << left.width << L"x" << left.height << L"  " << multiplier << L"x";
    if (time.flow_ms >= 0)
        std::wcout << L"  flow " << time.flow_ms << L" ms, fusion " << time.fusion_ms << L" ms";
    std::wcout << L'\n';
    return 0;
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc < 4 || argc > 12) {
        std::wcerr << L"Usage: frayxel.exe A.png B.png midpoint.png [model.json | --flow-only] "
                      L"[--performance] [--pixel-art] [--wide-motion] [--half-flow] [--luma8 | --luma-mixed] [--multiplier 2|3|4|5|6]\n"
                      L"Explicit multiplier selects pure flow. 3x through 6x write name-1.png, name-2.png, ...\n";
        return 2;
    }
    try {
        winrt::init_apartment();
        return process(argv, argc);
    } catch (const winrt::hresult_error& error) {
        std::wcerr << error.message().c_str() << L'\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
    }
    return 1;
}

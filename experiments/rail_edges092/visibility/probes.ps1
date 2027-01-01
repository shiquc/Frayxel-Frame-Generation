# Instrument the isolated private builds only. Keep the override DLLs in the test directory.
param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Bundle)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$src=(Resolve-Path "$PSScriptRoot/..").Path
$Bundle=(Resolve-Path $Bundle).Path
$Out=(Resolve-Path $Out).Path
if($Out.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase) -or $Out.StartsWith($Bundle,[StringComparison]::OrdinalIgnoreCase)){throw 'Use a separate test directory'}
function Write-Probe([string]$Name,[string]$Anchor,[string]$Code){
    $body=Get-Content "$repo/native/$Name.cpp" -Raw
    if(!$body.Contains($Anchor)){throw "Missing $Anchor"}
    ("#include <fstream>`n#include <vector>`n"+$body.Replace($Anchor,$Code+"`n"+$Anchor)) | Set-Content "$Out/$Name.cpp" -Encoding utf8NoBOM
}
Write-Probe 'gpu' 'check(device->CreateComputeShader(bytes.data' @"
        std::vector<char> blob;
        if(pass==fxshader::Timed) {
            std::ifstream f("probe.cso",std::ios::binary);
            if(f) {
                blob.assign(std::istreambuf_iterator<char>(f),{});
                bytes={reinterpret_cast<const unsigned char*>(blob.data()),blob.size()};
            }
        }
"@
Write-Probe 'd3d12' 'ComPtr<ID3D12PipelineState> pipeline;' @"
        std::vector<char> blob;
        std::ifstream f(std::string(pass.name)+".probe",std::ios::binary);
        if(f) {
            blob.assign(std::istreambuf_iterator<char>(f),{});
            ps.CS={blob.data(),blob.size()};
        }
"@
Write-Probe 'vk' 'VkShaderModule module;' @"
        std::vector<unsigned> blob;
        std::ifstream f(std::string(pass.name)+".spirv",std::ios::binary|std::ios::ate);
        if(f) {
            auto n=static_cast<size_t>(f.tellg());
            blob.resize(n/4);
            f.seekg(0);
            if(n%4 || !f.read(reinterpret_cast<char*>(blob.data()),n)) throw std::runtime_error("Bad SPIR-V");
            mi.codeSize=n;
            mi.pCode=blob.data();
        }
"@
$linePatch=@"
"Line correction");
        auto replace=[&](const char *name,ComPtr<ID3D11ComputeShader>& shader) {
            std::ifstream f(name,std::ios::binary);
            if(f) {
                std::vector<char> b((std::istreambuf_iterator<char>(f)),{});
                shader.Reset();
                check(device->CreateComputeShader(b.data(),b.size(),nullptr,&shader),name);
            }
        };
        replace("line_correct.dxbc",correct);
        replace("line_consensus.dxbc",consensus);
"@
$gpu=Get-Content "$Out/gpu.cpp" -Raw
$gpu.Replace('"Line correction");',$linePatch) | Set-Content "$Out/gpu.cpp" -Encoding utf8NoBOM
$extra=Get-Content "$PSScriptRoot/inject.h" -Raw
$bench=Get-Content "$src/bench.cpp" -Raw
$bench.Replace('struct Run {',"struct Run {`n$extra").Replace('shaders.push_back({"base",','fusion.emplace_back(); shaders.push_back({"base",').Replace('shaders.push_back({fs::path(argv[i])','loadFusion(argv[i]); shaders.push_back({fs::path(argv[i])').Replace('gpu->lines->correct=shaders.at(id).second;', 'bindFusion(id); gpu->lines->correct=shaders.at(id).second;') | Set-Content "$Out/bench.cpp" -Encoding utf8NoBOM
$local=Get-Content "$src/local/local.cpp" -Raw
$local.Replace('../bench.cpp','bench.cpp').Replace('if((mode=="spot" || mode=="tune") && !tune)', 'if(mode=="tune" && !tune)') | Set-Content "$Out/real.cpp" -Encoding utf8NoBOM
$code=Get-Content "$src/local/extras.cpp" -Raw
$code=$code.Replace('../bench.cpp','bench.cpp').Replace('if(mode=="screen") sources=',@"
    if(mode=="fresh") sources={"c374417_420","c191705_390","s196949_1300","c96281_900"};
    if(mode=="focus") sources={"c191705_654","f126878_532","s196949_670"};
    if(mode=="screen") sources=
"@.TrimEnd()).Replace('if(mode=="screen" &&', 'if(mode=="focus" && (s!=3 || n!=6)) continue; if(mode=="screen" &&').Replace('else if(mode=="masked"','else if(mode=="fresh" || mode=="focus" || mode=="masked"')
$start=$code.IndexOf('Input layers(')
$stop=$code.IndexOf('void stressCases(')
$shift=$code.Substring($start,$stop-$start).Replace('Input layers(','Input shifted(').Replace('x<96 && y>135 && y<225','x>=704 && y>180 && y<266').Replace('24+frame','69+frame').Replace('y+320','y+400').Replace('x+560','x+760')
$code=$code.Replace('void stressCases(',$shift+'void stressCases(').Replace('if(mode=="reserve") sources=', 'if(mode=="reserve" || mode=="shift") sources=').Replace('auto in=layers(n,s,velocity[v],plain?', 'auto in=mode=="shift" ? shifted(n,s,velocity[v],&video,&mask) : layers(n,s,velocity[v],plain?').Replace('else if(mode=="fresh"', 'else if(mode=="shift" || mode=="fresh"')
$entry=Get-Content "$PSScriptRoot/active.cpp" -Raw
($code.Substring(0,$code.IndexOf('int main(int argc'))+$entry) | Set-Content "$Out/active.cpp" -Encoding utf8NoBOM
$code | Set-Content "$Out/check.cpp" -Encoding utf8NoBOM
@"
cmake_minimum_required(VERSION 3.20)
project(Probe LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
include_directories("$repo/native" "$Bundle" "$Bundle/../experiments/native_sdr" "$src")
add_compile_definitions(FX_AUTO_PAN FX_LINE_FLOW FX_RANKED_FLOW FX_HDR_EDGES NOMINMAX WIN32_LEAN_AND_MEAN)
add_library(frayxel_d3d12 SHARED d3d12.cpp)
target_compile_definitions(frayxel_d3d12 PRIVATE FX12_BUILD)
target_link_libraries(frayxel_d3d12 PRIVATE d3d12)
add_library(frayxel_gpu SHARED gpu.cpp)
target_compile_definitions(frayxel_gpu PRIVATE FRAYXEL_BUILD FX_EMBED_SHADERS FX_OPTIONAL_COMPILER)
target_link_libraries(frayxel_gpu PRIVATE d3d11 dxgi)
add_executable(check check.cpp)
find_package(Vulkan REQUIRED)
add_library(frayxel_vk SHARED vk.cpp)
target_compile_definitions(frayxel_vk PRIVATE FXVK_BUILD)
target_link_libraries(frayxel_vk PRIVATE Vulkan::Vulkan)
add_executable(real real.cpp)
add_executable(bench bench.cpp)
add_executable(active active.cpp)
foreach(name IN ITEMS active check real bench)
target_compile_definitions(`${name} PRIVATE FRAYXEL_BUILD FX_EMBED_SHADERS)
target_link_libraries(`${name} PRIVATE d3d11 dxgi d3dcompiler)
target_compile_options(`${name} PRIVATE /openmp)
endforeach()
"@.Replace('\','/') | Set-Content "$Out/CMakeLists.txt" -Encoding utf8NoBOM
$vkFlags=Get-Content "$Bundle/../CMakeCache.txt" | Where-Object {$_ -match '^Vulkan_(INCLUDE_DIR|LIBRARY):'} | ForEach-Object {"-D$_"}
cmake -S $Out -B "$Out/probe" -A x64 @vkFlags
if($LASTEXITCODE){throw 'configure failed'}
cmake --build "$Out/probe" --config Release --parallel 3
if($LASTEXITCODE){throw 'compile failed'}
foreach($api in 'd3d11','d3d12','vk'){Copy-Item "$Bundle/sdr_$api.exe" "$Out/probe/Release/"}

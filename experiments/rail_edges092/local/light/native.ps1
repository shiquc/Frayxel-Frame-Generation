# Optional separate three-backend build. Run after run.ps1.
param(
    [Parameter(Mandatory)][string]$Out,
    [Parameter(Mandatory)][string]$BaselineBuild,
    [int[]]$Adapters=@(0,1)
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../../..").Path
$Out=(Resolve-Path $Out).Path
$BaselineBuild=(Resolve-Path $BaselineBuild).Path
$tree=Join-Path $Out 'sdk-src'
if(Test-Path $tree){throw 'Use a fresh output directory for the private build'}
$flags=@(Get-Content "$BaselineBuild/CMakeCache.txt" | Where-Object {
    $_ -match '^(FX_DXC|Vulkan_INCLUDE_DIR|Vulkan_LIBRARY):'
} | ForEach-Object { '-D'+$_ })
function Invoke-NativeRailTest([string]$Program,[string[]]$Parameters) {
    & $Program @Parameters
    if($LASTEXITCODE){throw "$Program failed with code $LASTEXITCODE"}
}
Invoke-NativeRailTest git @('-C',$root,'archive','--format=zip',"--output=$Out/source.zip",
    '668cb01','CMakeLists.txt','native','tests','frayxel','cmake','samples','experiments/native_sdr','LICENSE','README.md')
Expand-Archive "$Out/source.zip" -DestinationPath $tree
("#define FX_RAIL_LIGHT 1`n"+(Get-Content "$PSScriptRoot/../../candidate.hlsl" -Raw)) |
    Set-Content -LiteralPath "$tree/frayxel/line_flow.hlsl" -Encoding utf8NoBOM
Invoke-NativeRailTest cmake (@('-S',$tree,'-B',"$Out/sdk",'-A','x64','-DFRAYXEL_NATIVE_SDR=ON')+$flags)
Invoke-NativeRailTest cmake @('--build',"$Out/sdk",'--config','Release','--parallel','4')
Invoke-NativeRailTest ctest @('--test-dir',"$Out/sdk",'-C','Release','--output-on-failure')
Push-Location $Out
try {
    foreach($adapter in $Adapters) {
        $label=if($adapter -eq 1){'backends'}elseif($adapter -eq 0){'amd'}else{"adapter$adapter"}
        foreach($exe in 'frayxel_rt_test','rt_d3d12_test','rt_vk_test'){
            Invoke-NativeRailTest "$Out/sdk/Release/$exe.exe" @($adapter)
        }
        foreach($variant in 'base','light') {
            $bin=if($variant -eq 'base'){"$BaselineBuild/Release"}else{"$Out/sdk/Release"}
            Invoke-NativeRailTest node @("$PSScriptRoot/backends.mjs",$bin,"$root/build",$adapter,"$variant-$label.csv")
        }
    }
} finally {Pop-Location}

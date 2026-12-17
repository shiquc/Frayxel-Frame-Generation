# Run from an x64 MSVC developer shell. Keep all generated files outside the checkout.
param(
    [Parameter(Mandatory)][string]$Output,
    [string]$Toolkit = $env:CUDA_PATH,
    [ValidatePattern('^sm_[0-9]+$')][string]$Arch = 'sm_75',
    [switch]$Local
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$cuda = (Resolve-Path -LiteralPath $Toolkit).Path
$null = New-Item -Path $Output -ItemType Directory -Force
$dir = (Resolve-Path -LiteralPath $Output).Path
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
Push-Location $dir
try {
    $env:TEMP = $env:TMP = $dir
    $flags = @()
    if ($Local) { $flags += '-DFX_LOCAL=1' }
    & "$cuda\bin\nvcc.exe" "-arch=$Arch" -std=c++17 --use-local-env -O3 --use_fast_math @flags -c "$PSScriptRoot\midpoint.cu" -o mid.obj
    if ($LASTEXITCODE) { throw 'CUDA compilation failed' }
    & cl.exe /nologo /std:c++17 /EHsc /MT /O2 /LD /DFRAYXEL_BUILD /DNOMINMAX /DWIN32_LEAN_AND_MEAN "/I$root\native" "/I$cuda\include" "$PSScriptRoot\bench.cpp" mid.obj "$cuda\lib\x64\cudart_static.lib" d3d11.lib dxgi.lib d3dcompiler.lib /link /out:cuda37.dll
    if ($LASTEXITCODE) { throw 'Host compilation failed' }
    $shader = [IO.File]::ReadAllText("$root\frayxel\midpoint.hlsl")
    [IO.File]::WriteAllText("$dir\midpoint-performance.hlsl", "#define FX_PERFORMANCE 1`n$shader")
} finally {
    Pop-Location
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
}

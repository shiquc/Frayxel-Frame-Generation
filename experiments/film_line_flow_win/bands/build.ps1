param([string]$Fxc)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$out=Join-Path $root 'build/film091/bands'
New-Item -ItemType Directory -Force -Path $out | Out-Null
if(!$Fxc){
    $Fxc=(Get-ChildItem -Path "${env:ProgramFiles(x86)}/Windows Kits/10/bin/*/x64/fxc.exe" |
          Sort-Object FullName -Descending | Select-Object -First 1).FullName
}
if(!$Fxc){throw 'Supply the path to Windows SDK fxc.exe'}
$Bundle="$root/build/film091/sdk/Release"
if(!(Test-Path -LiteralPath "$Bundle/embedded_shaders.h")){
    cmake -S $root -B "$root/build/film091/sdk" -A x64
    if($LASTEXITCODE){throw 'SDK configuration failed'}
    cmake --build "$root/build/film091/sdk" --target frayxel_gpu --config Release
    if($LASTEXITCODE){throw 'SDK build failed'}
}
foreach($entry in 'profiles','consensus','correct'){
    & $Fxc /nologo /WX /O3 /T cs_5_0 /E main /Fo "$out/$entry.cso" "$PSScriptRoot/$entry.hlsl"
    if($LASTEXITCODE){throw "Compilation failed for $entry"}
}
cmake -S $PSScriptRoot -B "$out/probe" -A x64 "-DBUNDLE=$Bundle"
if($LASTEXITCODE){throw 'Probe configuration failed'}
cmake --build "$out/probe" --config Release
if($LASTEXITCODE){throw 'Probe build failed'}

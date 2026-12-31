param([string]$Python='python', [string]$Bundle, [string]$Fxc)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$out=Join-Path $root 'build/film091'
if(!$Fxc){
    $Fxc=(Get-ChildItem -Path "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\fxc.exe" |
          Sort-Object FullName -Descending | Select-Object -First 1).FullName
}
if(!$Fxc){throw 'Supply the path to Windows SDK fxc.exe'}
if(!$Bundle){
    cmake -S $root -B "$out/sdk" -A x64
    if($LASTEXITCODE){throw 'SDK configuration failed'}
    cmake --build "$out/sdk" --target frayxel_gpu --config Release
    if($LASTEXITCODE){throw 'SDK build failed'}
    $Bundle="$out/sdk/Release"
}
& $Python -B "$PSScriptRoot/port.py" $out
if($LASTEXITCODE){throw 'Shader conversion failed'}
foreach($entry in 'gate','profiles','consensus','filter','refine','lite'){
    & $Fxc /nologo /O3 /T cs_5_0 /E main /Fo "$out/$entry.cso" "$out/$entry.hlsl"
    if($LASTEXITCODE){throw "Compilation failed for $entry"}
}
cmake -S $PSScriptRoot -B "$out/probe" -A x64 "-DBUNDLE=$((Resolve-Path $Bundle).Path)"
if($LASTEXITCODE){throw 'Probe configuration failed'}
cmake --build "$out/probe" --config Release
if($LASTEXITCODE){throw 'Probe build failed'}

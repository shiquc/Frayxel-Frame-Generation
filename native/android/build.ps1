param([string]$Dxc=$env:FX_DXC,[switch]$SkipTests,[string]$RefinedDir)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\scripts\env.ps1" -RefinedDir $RefinedDir
if(!$Dxc) {
    $Dxc=(Get-Command dxc.exe -CommandType Application).Source
}
$bins="$workRoot\build\shaders"
$enabled=if($RefinedDir){'ON'}else{'OFF'}
Invoke-FxTool cmake.exe -S "$sdkRoot\shaders" -B $bins -G Ninja "-DDXC:FILEPATH=$Dxc" `
    "-DFRAYXEL_RANKED_FLOW=$enabled" "-DFRAYXEL_LINE_FLOW=$enabled" "-DFRAYXEL_HDR_EDGES=$enabled"
Invoke-FxTool cmake.exe --build $bins --parallel 4
foreach($abi in 'arm64-v8a','x86_64') {
    $build="$workRoot\build\$abi"
    Build-FxNative $sdkRoot $build $abi @("-DFX_SHADERS:PATH=$bins")
    Invoke-FxTool cmake.exe --install $build --prefix $dest --strip
}
if(!$SkipTests){
    foreach ($abi in 'arm64-v8a','x86_64') {
        Build-FxNative "$dest\sample" "$workRoot\build\sample-$abi" $abi @()
        Build-FxNative "$sdkRoot\tests" "$workRoot\build\tests-$abi" $abi @("-DFX_SDK:PATH=$dest")
    }
}

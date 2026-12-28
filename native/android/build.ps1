param([string]$Dxc=$env:FX_DXC,[switch]$SkipTests)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\scripts\env.ps1"
if(!$Dxc) {
    $Dxc=(Get-Command dxc.exe -CommandType Application).Source
}
$bins="$sdkRoot\build\shaders"
Invoke-FxTool cmake.exe -S "$sdkRoot\shaders" -B $bins -G Ninja "-DDXC:FILEPATH=$Dxc"
Invoke-FxTool cmake.exe --build $bins --parallel 4
foreach($abi in 'arm64-v8a','x86_64') {
    $build="$sdkRoot\build\$abi"
    Build-FxNative $sdkRoot $build $abi @("-DFX_SHADERS:PATH=$bins")
    Invoke-FxTool cmake.exe --install $build --prefix $dest --strip
}
if(!$SkipTests){
    foreach ($abi in 'arm64-v8a','x86_64') {
        Build-FxNative "$dest\sample" "$sdkRoot\build\sample-$abi" $abi @()
        Build-FxNative "$sdkRoot\tests" "$sdkRoot\build\tests-$abi" $abi @("-DFX_SDK:PATH=$dest")
    }
}

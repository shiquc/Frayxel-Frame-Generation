param([string]$Serial,[string]$RefinedDir)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\scripts\env.ps1" -RefinedDir $RefinedDir
& "$sdkRoot\scripts\verify-sdk.ps1" -RefinedDir $RefinedDir
if (!$Serial) {
    'Static checks only. Use test.cmd -Serial <adb-device> for runtime regression.'
    return
}
function Invoke-FxDevice { Invoke-FxTool adb.exe -s $Serial @args }
$abi=(Invoke-FxDevice shell getprop ro.product.cpu.abi).Trim()
switch ($abi) {
    'arm64-v8a' { $record='phone-sha.log' }
    'x86_64'    { $record='emulator.log' }
    default     { throw "Unsupported device ABI: $abi" }
}
$library="$dest\jniLibs\$abi\libfrayxel_vk.so"
$dir='/data/local/tmp/fxfg-'+[guid]::NewGuid().ToString('N')
Invoke-FxDevice shell "mkdir $dir"
try {
    Invoke-FxDevice push $library "$workRoot\build\tests-$abi\fx_abi" "$workRoot\build\tests-$abi\fx_realtime" "$workRoot\build\sample-$abi\fx_pair" "$dir/"
    $digest=Invoke-FxDevice shell "cd $dir && sha256sum libfrayxel_vk.so"
    if (($digest -split '\s+')[0] -ne (Get-FileHash $library).Hash) {throw 'Device library mismatch'}
    $run="cd $dir && export LD_LIBRARY_PATH=$dir && chmod 755 fx_abi fx_pair fx_realtime && ./fx_abi && ./fx_pair 2>&1 && ./fx_realtime 2>&1"
    Invoke-FxDevice shell $run | Tee-Object -FilePath "$workRoot\logs\regression-$abi.log"
    $digest | Set-Content -Encoding ascii "$workRoot\logs\$record"
} finally {
    Invoke-FxDevice shell "cd $dir && rm -f libfrayxel_vk.so fx_abi fx_pair fx_realtime generated2.rgba generated3.rgba generated4.rgba generated5.rgba generated6.rgba && cd .. && rmdir $dir"
}

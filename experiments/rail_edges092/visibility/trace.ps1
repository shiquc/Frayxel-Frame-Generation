# First generate pair.bin via compare.mjs. Run after loading variants.ps1.
$probe=Get-Content "$PSScriptRoot/readout.hlsli" -Raw
$inject='float4 composeColor(uint2 id) {'
Write-Backend debug $mid.Replace($inject,"$inject`n$probe")
Write-Backend stable $start.Replace($inject,"$inject`n"+$probe.Replace('float2 a1=pp+gap','precise float2 a1=pp+gap'))
Push-Location $Out
try {
    foreach($a in 1,0){
        node "$PSScriptRoot/trace.mjs" $a
        if($LASTEXITCODE){throw 'trace failed'}
    }
}finally{Pop-Location}

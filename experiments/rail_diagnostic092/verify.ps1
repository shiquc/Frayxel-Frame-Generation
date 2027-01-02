param([string]$Work=(Join-Path $env:TEMP ("ranked-flow-check-"+[guid]::NewGuid())))
$ErrorActionPreference='Stop'
$out=(New-Item -ItemType Directory -Path $Work).FullName
function Invoke-Report([string]$Script,[string[]]$Options,[string]$Name){
    & node "$PSScriptRoot/$Script.mjs" @Options > "$out/$Name.txt"
    if($LASTEXITCODE){throw "$Name failed"}
    Write-Output "$Name OK"
}
foreach($study in 'rank_neighbors','dual','temporal','temporal/invalidation'){
    Expand-Archive -LiteralPath "$PSScriptRoot/$study/records.zip" -DestinationPath "$out/$study"
}
Expand-Archive -LiteralPath "$PSScriptRoot/records.zip" -DestinationPath "$out/diagnostic"
Invoke-Report 'audit' @("$out/diagnostic",'all') 'diagnostic'
Invoke-Report 'rank_neighbors/audit' @("$out/rank_neighbors") 'rank-neighbors'
foreach($family in 'profiles','paths'){
    foreach($mode in 'all','cross','general','time'){
        Invoke-Report 'dual/audit' @("$out/dual/$family",$mode,"$out/diagnostic") "dual-$family-$mode"
    }
}
Invoke-Report 'dual/report' @("$out/dual","$out/dual.html") 'dual-report'
foreach($mode in 'smoke','marked','stress','sequence','time'){
    Invoke-Report 'temporal/audit' @("$out/temporal",$mode,"$out/diagnostic") "history-$mode"
}
$prior="$out/temporal"
foreach($study in 'invalidation','profile'){
    $data="$out/temporal/invalidation/$study"
    foreach($mode in 'smoke','marked','stress','offset','sequence','general'){
        Invoke-Report 'temporal/audit' @($data,$mode,"$out/diagnostic") "$study-$mode"
    }
    Invoke-Report 'temporal/invalidation/compare' @($data,$prior) "$study-compare"
    $prior=$data
}
& "$PSScriptRoot/temporal/ownership/verify.ps1" -Work "$out/ownership"
Write-Output "All six archives verified. Reports saved under $out"

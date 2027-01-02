param([string]$Work=(Join-Path $env:TEMP ("rail-trace-"+[guid]::NewGuid())))
$ErrorActionPreference='Stop'
$dir=(New-Item -ItemType Directory -Path $Work).FullName
$lab=(Resolve-Path "$PSScriptRoot/..").Path
Expand-Archive -LiteralPath "$PSScriptRoot/records.zip" -DestinationPath "$dir/current"
Expand-Archive -LiteralPath "$lab/invalidation/records.zip" -DestinationPath "$dir/prior"
function Invoke-Audit([string]$Script,[string[]]$Options,[string]$Log){
    & node $Script @Options > $Log
    if($LASTEXITCODE){throw "Audit failed in $Log"}
}
foreach($study in 'invalidation','profile','guard','radial'){
    $data="$dir/current/$study"
    $modes='smoke','stress','offset'
    if($study -in 'guard','radial'){
        $modes+='marked','sequence','general'
        Invoke-Audit "$lab/invalidation/compare.mjs" @($data,"$dir/prior/invalidation") "$data/comparison.txt"
    }
    foreach($mode in $modes){
        Invoke-Audit "$lab/audit.mjs" @($data,$mode) "$data/$mode.txt"
        Write-Output "$study $mode OK"
    }
}
Invoke-Audit "$PSScriptRoot/audit.mjs" @("$dir/current","$dir/prior") "$dir/trace.txt"
Write-Output "Layer checks OK. Reports saved under $dir"

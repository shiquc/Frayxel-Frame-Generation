param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [string]$Fxc='fxc.exe',
    [int]$Adapter=1
)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$Bundle=(Resolve-Path $Bundle).Path
$Out=(New-Item -ItemType Directory -Force -Path $Out).FullName
$src=Get-Content "$repo/frayxel/ranked_flow/rank.hlsl" -Raw -Encoding utf8
$src|Set-Content "$Out/9.hlsl" -Encoding utf8NoBOM
$edits=[ordered]@{
    'float2 props[9];'='float2 props[13];'
    'props[8] = 0;'='props[8] = 0; [unroll] for(int t=0;t<4;t++) props[t+9]=local[t];'
    'k < 9;'='k < 13;'
}
foreach($key in $edits.Keys){
    if($src.Split([string[]]@($key),[StringSplitOptions]::None).Count -ne 2){throw "Rank source changed at $key"}
    $src=$src.Replace($key,$edits[$key])
}
$src|Set-Content "$Out/13.hlsl" -Encoding utf8NoBOM
foreach($n in 9,13){
    & $Fxc /nologo /O3 /T cs_5_0 /E main /Fo "$Out/$n.cso" "$Out/$n.hlsl"
    if($LASTEXITCODE){throw 'FXC failed'}
}
cmake -S $PSScriptRoot -B "$Out/build" -A x64 "-DBUNDLE=$Bundle"
if($LASTEXITCODE){throw 'Configure failed'}
cmake --build "$Out/build" --config Release
if($LASTEXITCODE){throw 'Build failed'}
foreach($tier in 0,2){
    & "$Out/build/Release/neighbors.exe" $Adapter $tier "$repo/build/geometry091/frames" $Out
    if($LASTEXITCODE){throw "Failed tier $tier"}
}
node "$PSScriptRoot/audit.mjs" $Out
if($LASTEXITCODE){throw 'Audit failed'}

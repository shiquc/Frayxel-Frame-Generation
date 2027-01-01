# Isolated replay on the original two-adapter system. Use a fresh working directory.
param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Bundle,
      [string]$Fxc='fxc.exe',[string]$Dxc='dxc.exe',[string]$Ffmpeg='ffmpeg.exe')
$ErrorActionPreference='Stop'
if(Test-Path -LiteralPath $Out){throw 'Select a new directory outside the checkout'}
$Out=(New-Item -ItemType Directory -Path $Out).FullName
$Bundle=(Resolve-Path $Bundle).Path
$base=$PSScriptRoot
$repo=(Resolve-Path "$base/../../..").Path
& "$base/probes.ps1" $Out $Bundle
& "$base/../decode.ps1" $repo $Out $Ffmpeg
$Light="$Out/light.cso"
$source="$base/../candidate.hlsl"
$flags=@('/nologo','/O3','/WX','/T','cs_5_0','/D','FX_RAIL_LIGHT=1','/E')
& $Fxc @flags correctLines /Fo $Light $source
if($LASTEXITCODE){throw 'light'}
& $Fxc @flags lineConsensus /Fo "$Out/light.consensus.cso" $source
if($LASTEXITCODE){throw 'light consensus'}
. "$base/variants.ps1" $Out $Light $Fxc $Dxc
. "$base/more.ps1"
. "$base/guard.ps1"
. "$base/stability.ps1"
. "$base/final.ps1"
Copy-Item "$Out/light.consensus.cso" "$Out/line_consensus.cso"
Copy-Item $Light "$Out/line_correct.cso"
$check="$Out/probe/Release/check.exe"
& $check pair 1 0 $Out "$Out/size.csv" $Light "$Out/combined.cso"
if($LASTEXITCODE){throw 'pair'}
function Invoke-BackendRun([int]$Card,[string]$File,[string[]]$Cases) {
    node "$base/compare.mjs" $Bundle $Card $File @Cases
    if($LASTEXITCODE){throw $File}
}
Push-Location $Out
try {
    foreach($card in 0,1){
        Invoke-BackendRun $card "guard$card.csv" @('control','original','exact','inside','allow')
        Invoke-BackendRun $card "stable$card.csv" @('quiet','tolerant','round')
        Invoke-BackendRun $card "final-api$card.csv" @('control','round','combined')
    }
    Invoke-BackendRun 1 'compare1.csv' @('both','project','wide','fenced')
    & $Fxc @compose /Gis /Fo strict.cso "$repo/frayxel/midpoint.hlsl"
    if($LASTEXITCODE){throw 'strict'}
    Copy-Item original.dxbc fast.cso
    Copy-Item "$Bundle/../experiments/native_sdr/shaders/paired.dxil" normal.dxil
    Invoke-BackendRun 1 'cross.csv' @('control','fast.cso','strict.cso','normal.dxil')
    . "$base/trace.ps1"
} finally {Pop-Location}
$line=Get-Content $source -Raw
foreach($id in 'noOff','noFix','neither') {
    $body=$line
    if($id -ne 'noFix'){$body=$body.Replace('gain=max(gain,trusted*off);','')}
    if($id -ne 'noOff'){$body=$body.Replace('gain*=smoothstep(.0001f,.003f,stationaryError);','')}
    $body|Set-Content "$Out/$id.hlsl" -Encoding utf8NoBOM
    & $Fxc @flags correctLines /Fo "$Out/$id.cso" "$Out/$id.hlsl"
    if($LASTEXITCODE){throw $id}
    Copy-Item "$Out/light.consensus.cso" "$Out/$id.consensus.cso"
}
$screens=[ordered]@{focus=@('noOff','noFix','neither');selected=@('repeat','side8','side16','side24');options=$variants.Keys}
foreach($key in $screens.Keys){
    $cases=$screens[$key] | ForEach-Object {"$Out/$_.cso"}
    & $check focus 1 0 $Out "$Out/$key.csv" $Light @cases
    if($LASTEXITCODE){throw $key}
}
foreach($tier in 0,2){
    foreach($mode in 'masked','reserve','fresh','spot','stress'){
        $tool=switch($mode){'spot'{'real'};'stress'{'bench'};default{'check'}}
        $data=if($tool -eq 'check'){$Out}else{"$repo/build"}
        & "$Out/probe/Release/$tool.exe" $mode 1 $tier $data "$Out/$mode$tier.csv" $Light "$Out/axis.cso" "$Out/inward.cso"
        if($LASTEXITCODE){throw $mode}
    }
}
& "$base/validate.ps1" $Out $Light
& "$base/validate.ps1" $Out $Light -Timing
foreach($t in 0,2){
    & "$Out/probe/Release/active.exe" time 1 $t $Out "$Out/final-active$t.csv" $Light "$Out/guardOnly.cso" "$Out/combined.cso"
    if($LASTEXITCODE){throw 'active'}
}
. "$base/cost.ps1"
& "$base/extra.ps1" $Out $Bundle
& "$base/review.ps1" $Out $Light
Push-Location $Out
try{
    node "$base/audit.mjs"
    if($LASTEXITCODE){throw 'audit'}
}finally{Pop-Location}

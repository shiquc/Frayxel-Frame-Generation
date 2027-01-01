# Build the official ranked-flow Release bundle before launching this standalone lab.
param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe',
    [string]$Ffmpeg='ffmpeg.exe',
    [switch]$SyntheticOnly
)
$ErrorActionPreference='Stop'
$Repo=(Resolve-Path "$PSScriptRoot/../..").Path
$Bundle=(Resolve-Path $Bundle).Path
New-Item -ItemType Directory -Path $Out -Force | Out-Null
$Out=(Resolve-Path $Out).Path
function Invoke-CheckedCommand([string]$Command, [string[]]$Parameters) {
    & $Command @Parameters
    if($LASTEXITCODE){throw "$Command failed with code $LASTEXITCODE"}
}
Invoke-CheckedCommand cmake @('-S',$PSScriptRoot,'-B',"$Out/replay",'-A','x64',"-DBUNDLE=$Bundle")
Invoke-CheckedCommand cmake @('--build',"$Out/replay",'--config','Release','--parallel','4')
$bench="$Out/replay/Release/bench.exe"
$target="$Out/candidate.cso"
$flags=@('/nologo','/T','cs_5_0','/O3','/WX','/E')
Invoke-CheckedCommand $Fxc ($flags+@('correctLines','/Fo',$target,"$PSScriptRoot/candidate.hlsl"))
Invoke-CheckedCommand $Fxc ($flags+@('lineConsensus','/Fo',"$Out/candidate.consensus.cso","$PSScriptRoot/candidate.hlsl"))
Invoke-CheckedCommand $Fxc ($flags+@('correctLines','/Fo',"$Out/copy.cso","$PSScriptRoot/copy.hlsl"))
if(!$SyntheticOnly){& "$PSScriptRoot/decode.ps1" $Repo $Out $Ffmpeg}
foreach($tier in 0,2) {
    $modes=@('positive','synth','stress')
    if(!$SyntheticOnly){$modes+=@('time','dev','nine','hold','general','probe')}
    foreach($mode in $modes) {
        $frames=if($mode -eq 'nine'){$Out}else{"$Repo/build"}
        $prefix=if($mode -in 'dev','hold','general','nine'){'final-'}else{''}
        Invoke-CheckedCommand $bench @($mode,$Adapter,$tier,$frames,"$Out/$prefix$mode$tier.csv",$target)
    }
}
if(!$SyntheticOnly) {
    Invoke-CheckedCommand $bench @('dev',$Adapter,0,"$Repo/build","$Out/devbase.csv","$Out/copy.cso")
    Invoke-CheckedCommand $bench @('examples',$Adapter,0,$Out,"$Out/examples.csv",$target)
    Push-Location $Out
    try { Invoke-CheckedCommand node @("$PSScriptRoot/viewer.mjs") }
    finally { Pop-Location }
}

# Third pass, using the private harness built by ../run.ps1.
param(
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe'
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../../..").Path
$Out=(Resolve-Path $Out).Path
$bench="$Out/bench/Release/bench.exe"
$localTool="$Out/extras/Release/local.exe"
$extras="$Out/extras/Release/extras.exe"
$shader="$PSScriptRoot/../../candidate.hlsl"
$shield="$Out/shield.cso"
$light="$Out/light.cso"
function Invoke-LightTest([string]$Program,[string[]]$Parameters) {
    & $Program @Parameters
    if($LASTEXITCODE){throw "$Program failed with code $LASTEXITCODE"}
}
$flags=@('/nologo','/O3','/WX','/T','cs_5_0','/D','FX_RAIL_LIGHT=1','/E')
Invoke-LightTest $Fxc ($flags+@('correctLines','/Fo',$light,$shader))
Invoke-LightTest $Fxc ($flags+@('lineConsensus','/Fo',"$Out/light.consensus.cso",$shader))
foreach($tier in 0,2) {
    foreach($mode in 'time','valid','general','stress','tune') {
        $program=if($mode -in 'valid','tune'){$localTool}else{$bench}
        Invoke-LightTest $program @($mode,$Adapter,$tier,"$root/build","$Out/light-$mode$tier.csv",$light)
    }
    foreach($mode in 'masked','reserve','activity') {
        $inputRoot=if($mode -eq 'activity'){"$root/build"}else{$Out}
        Invoke-LightTest $extras @($mode,$Adapter,$tier,$inputRoot,"$Out/light-$mode$tier.csv",$shield,$light)
    }
}
Invoke-LightTest $extras @('pictures',$Adapter,0,"$root/build","$Out/light-pictures.csv",$shield,$light)
Invoke-LightTest $extras @('pair',$Adapter,0,$Out,"$Out/size.csv",$shield,$light)
Push-Location $Out
try {Invoke-LightTest node @("$PSScriptRoot/inspect.mjs")}
finally {Pop-Location}

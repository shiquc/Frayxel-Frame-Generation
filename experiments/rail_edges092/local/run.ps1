# Windows standalone replay. Use a working folder outside the source tree.
param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe',
    [string]$Ffmpeg='ffmpeg.exe',
    [string]$Dxc,
    [string]$SpirvVal
)
$ErrorActionPreference='Stop'
$parent=(Resolve-Path "$PSScriptRoot/..").Path
$repo=(Resolve-Path "$parent/../..").Path
$bundlePath=(Resolve-Path $Bundle).Path
New-Item -ItemType Directory -Path $Out -Force | Out-Null
$Out=(Resolve-Path $Out).Path
function Invoke-RailCheck([string]$Program,[string[]]$Parameters) {
    & $Program @Parameters
    if($LASTEXITCODE){throw "$Program failed with code $LASTEXITCODE"}
}
foreach($target in 'bench','extras') {
    $source=if($target -eq 'bench'){$parent}else{$PSScriptRoot}
    Invoke-RailCheck cmake @('-S',$source,'-B',"$Out/$target",'-A','x64',"-DBUNDLE=$bundlePath")
    Invoke-RailCheck cmake @('--build',"$Out/$target",'--config','Release','--parallel','4')
}
$bench="$Out/bench/Release/bench.exe"
$localTool="$Out/extras/Release/local.exe"
$extras="$Out/extras/Release/extras.exe"
foreach($name in 'candidate','shield') {
    $file=if($name -eq 'shield'){"$PSScriptRoot/shield.hlsl"}else{"$parent/candidate.hlsl"}
    $opts=@('/nologo','/O3','/WX','/T','cs_5_0','/E')
    Invoke-RailCheck $Fxc ($opts+@('correctLines','/Fo',"$Out/$name.cso",$file))
    Invoke-RailCheck $Fxc ($opts+@('lineConsensus','/Fo',"$Out/$name.consensus.cso",$file))
}
if($Dxc) {
    foreach($entry in 'lineProfiles','lineConsensus','correctLines') {
        $flags=@('-T','cs_6_0','-O3','-WX','-DFX_FOUR_SRVS=1','-E',$entry)
        Invoke-RailCheck $Dxc ($flags+@('-Fo',"$Out/$entry.dxil","$PSScriptRoot/shield.hlsl"))
        $vk=@('-spirv','-fspv-target-env=vulkan1.1','-fvk-t-shift','1','0','-fvk-s-shift','5','0','-fvk-u-shift','6','0')
        Invoke-RailCheck $Dxc ($flags+$vk+@('-Fo',"$Out/$entry.spv","$PSScriptRoot/shield.hlsl"))
        if($SpirvVal){Invoke-RailCheck $SpirvVal @('--target-env','vulkan1.1',"$Out/$entry.spv")}
    }
}
& "$parent/decode.ps1" $repo $Out $Ffmpeg
$shield="$Out/shield.cso"
$first="$Out/candidate.cso"
Invoke-RailCheck $localTool @('evidence',$Adapter,0,"$repo/build","$Out/evidence.csv",$shield)
foreach($tier in 0,2) {
    foreach($mode in 'time','synth','stress','tune','valid','general') {
        $program=if($mode -in 'tune','valid'){$localTool}else{$bench}
        Invoke-RailCheck $program @($mode,$Adapter,$tier,"$repo/build","$Out/$mode$tier.csv",$shield)
    }
    Invoke-RailCheck $extras @('layers',$Adapter,$tier,$Out,"$Out/layers$tier.csv",$first,$shield)
    Invoke-RailCheck $extras @('masked',$Adapter,$tier,$Out,"$Out/masked$tier.csv",$first,$shield)
}
Invoke-RailCheck $extras @('movie',$Adapter,0,$Out,"$Out/movie.csv",$first,$shield)
Push-Location $Out
try {Invoke-RailCheck node @("$PSScriptRoot/review.mjs")}
finally {Pop-Location}

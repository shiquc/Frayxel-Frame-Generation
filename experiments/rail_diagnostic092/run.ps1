param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe',
    [string]$Ffmpeg='ffmpeg.exe',
    [ValidateSet('all','smoke','synthetic')][string]$Mode='all',
    [switch]$TrialOnly,
    [switch]$SearchOnly
)
$ErrorActionPreference='Stop'
if(($TrialOnly -or $SearchOnly) -and $Mode -ne 'all'){throw 'Partial replay requires a completed full diagnostic run'}
$repo=(Resolve-Path "$PSScriptRoot/../..").Path
$Bundle=(Resolve-Path $Bundle).Path
$Out=(New-Item -ItemType Directory -Force -Path $Out).FullName
function Invoke-LabCommand([string]$Program,[string[]]$Options){
    & $Program @Options
    if($LASTEXITCODE){throw "$Program failed ($LASTEXITCODE)"}
}
function Write-ShaderVariant([string]$File,[string]$Anchor,[string]$Edit,[string]$Name){
    $src=Get-Content -Raw -Encoding utf8 "$repo/frayxel/$File"
    if($src.Split([string[]]@($Anchor),[StringSplitOptions]::None).Count -ne 2){throw "Check shader anchor in $File"}
    $src.Replace($Anchor,$Edit) | Set-Content "$Out/$Name.hlsl" -Encoding utf8NoBOM
}
# Only remove the border colour update. Keep HUD, phase, precision and all other passes.
Write-ShaderVariant 'midpoint.hlsl' 'rgb = resolveBorder(id, rgb, a.f1.z, a.f1.y);' 'rgb = rgb;' 'noEdge'
# Use the production proposal builder. info.z selects a raw proposal in a separate dispatch.
Write-ShaderVariant 'ranked_flow/rank.hlsl' 'int s = rev ? 1 : 0;' 'if(info.z<9) return props[info.z]; int s = rev ? 1 : 0;' 'proposals'
$flags=@('/nologo','/T','cs_5_0','/O3')
$rgb=$flags+@('/E','packRgb','/DFX_RANKED_FLOW=1','/DFX_AUTO_CUT=1','/DFX_FLOW_ONLY=1','/DFX_PACK_RGB=1')
Invoke-LabCommand $Fxc ($rgb+@('/Fo',"$Out/edgeOff.cso","$Out/noEdge.hlsl"))
Invoke-LabCommand $Fxc ($rgb+@('/DFX_TIMED=1','/DFX_TIMED_PAIR=1','/Fo',"$Out/edgeOffPair.cso","$Out/noEdge.hlsl"))
Invoke-LabCommand $Fxc ($flags+@('/E','main','/Fo',"$Out/props.cso","$Out/proposals.hlsl"))
Invoke-LabCommand $Fxc ($flags+@('/E','main','/Fo',"$Out/inject.cso","$PSScriptRoot/inject.hlsl"))
Invoke-LabCommand $Fxc ($flags+@('/E','correctLines','/Fo',"$Out/pass.cso","$PSScriptRoot/../rail_edges092/copy.hlsl"))
if($Mode -eq 'all'){
    $rank=Get-Content -Raw -Encoding utf8 "$repo/frayxel/ranked_flow/rank.hlsl"
    $helpers=Get-Content -Raw -Encoding utf8 "$PSScriptRoot/endpoints.hlsli"
    if(!$rank.Contains('return chosen;') -or !$rank.Contains('inline float2 pickMotion')){throw 'Rank shader changed'}
    $rank.Replace('inline float2 pickMotion',"$helpers`ninline float2 pickMotion").Replace('return chosen;','return compareEndpoints(chosen,props,p,rev);') | Set-Content "$Out/compare.hlsl" -Encoding utf8NoBOM
    Invoke-LabCommand $Fxc ($flags+@('/E','main','/Fo',"$Out/endpoints.cso","$Out/compare.hlsl"))
    Invoke-LabCommand $Fxc ($flags+@('/E','main','/DVERIFY_RETURN=1','/Fo',"$Out/guarded.cso","$Out/compare.hlsl"))
}
Invoke-LabCommand cmake @('-S',$PSScriptRoot,'-B',"$Out/build",'-A','x64',"-DBUNDLE=$Bundle")
Invoke-LabCommand cmake @('--build',"$Out/build",'--config','Release')
if($Mode -eq 'all'){& "$PSScriptRoot/../rail_edges092/decode.ps1" $repo $Out $Ffmpeg}
foreach($t in 0,2){
    if(!$TrialOnly -and !$SearchOnly){Invoke-LabCommand "$Out/build/Release/diagnostic.exe" @($Adapter,$t,"$repo/build",$Out,$Mode)}
    if($Mode -eq 'all'){
        if(!$SearchOnly){Invoke-LabCommand "$Out/build/Release/diagnostic.exe" @($Adapter,$t,"$repo/build",$Out,'trial')}
        Invoke-LabCommand "$Out/build/Release/diagnostic.exe" @($Adapter,$t,"$repo/build",$Out,'search')
    }
}
Invoke-LabCommand node @("$PSScriptRoot/audit.mjs",$Out,$Mode)

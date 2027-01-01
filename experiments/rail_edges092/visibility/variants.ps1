param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Light,[string]$Fxc='fxc.exe',[string]$Dxc='dxc.exe',[switch]$FunctionsOnly)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$Out=(Resolve-Path $Out).Path
$mid=Get-Content "$repo/frayxel/midpoint.hlsl" -Raw
$lightName=[IO.Path]::ChangeExtension($Light,'.consensus.cso')
$defs='FX_AUTO_CUT=1','FX_FLOW_ONLY=1','FX_TIMED=1','FX_TIMED_PAIR=1','FX_RANKED_FLOW=1'
$compose=@('/nologo','/O3','/T','cs_5_0','/E','composeAt')+@($defs | ForEach-Object {"/D$_"})
$support=Get-Content "$PSScriptRoot/support.hlsli" -Raw
function Write-Fusion([string]$Label,[string]$Code) {
    $h="$Out/$Label.hlsl"
    $Code|Set-Content $h -Encoding utf8NoBOM
    Copy-Item $Light "$Out/$Label.cso"
    Copy-Item $lightName "$Out/$Label.consensus.cso"
    $rgb='/nologo','/O3','/T','cs_5_0','/E','packRgb','/DFX_RANKED_FLOW=1','/DFX_AUTO_CUT=1','/DFX_FLOW_ONLY=1','/DFX_PACK_RGB=1'
    & $Fxc @rgb /Fo "$Out/$Label.packed" $h *> "$Out/$Label.pack.log"
    if($LASTEXITCODE){throw "Failed $Label.pack"}
    & $Fxc @rgb /DFX_TIMED=1 /DFX_TIMED_PAIR=1 /Fo "$Out/$Label.pair" $h *> "$Out/$Label.pair.log"
    if($LASTEXITCODE){throw "Failed $Label.pair"}
}
function Write-Backend([string]$Label,[string]$Code) {
    $h="$Out/$Label.hlsl"
    $Code|Set-Content $h -Encoding utf8NoBOM
    & $Fxc @compose /Fo "$Out/$Label.dxbc" $h *> "$Out/$Label.log"
    if($LASTEXITCODE){throw "Failed $Label.dxbc"}
    $opts=@('-T','cs_6_0','-E','composeAt')+@($defs|ForEach-Object {"-D$_"})
    & $Dxc @opts -Gis -Fo "$Out/$Label.dxil" $h
    if($LASTEXITCODE){throw "Failed $Label.dxil"}
    & $Dxc @opts -spirv '-fspv-target-env=vulkan1.1' -fvk-t-shift 1 0 -fvk-s-shift 5 0 -fvk-u-shift 6 0 -Fo "$Out/$Label.spv" $h
    if($LASTEXITCODE){throw "Failed $Label.spv"}
}
$start=$mid.Replace('    float2 start = p + distanceToSource','    precise float2 start = p + distanceToSource')
$inside=$mid.Replace('!outside(start) && length','all(min(start, float2(size)-1-start) > 0.0001f) && length')
$allow=$mid.Replace('!outside(start) && length','all(min(start, float2(size)-1-start) >= -0.0001f) && length')
if($FunctionsOnly){return}
Write-Backend 'original' $mid
Write-Backend 'exact' $start
Write-Backend 'inside' $inside
Write-Backend 'allow' $allow
Write-Fusion 'repeat' $mid
foreach($k in 8,16,24) {
    $alt=$mid.Replace('float2 speed = float2(dot(v.xy,axis)',"$support`n    float2 speed = float2(dot(v.xy,axis)")
    Write-Fusion "side$k" ("#define FX_NEAR ($k.f/48.f)`n"+$alt)
}

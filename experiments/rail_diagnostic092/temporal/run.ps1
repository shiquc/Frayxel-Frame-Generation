param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe',
    [string]$Ffmpeg='ffmpeg.exe',
    [ValidateSet('smoke','marked','stress','time','sequence','offset','general')][string]$Mode='marked',
    [ValidateSet('history','invalidation','profile','guard','radial')][string]$Study='history',
    [switch]$ReuseBuild,
    [switch]$TraceEndpoints
)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$Bundle=(Resolve-Path $Bundle).Path
$Out=(New-Item -ItemType Directory -Force -Path $Out).FullName
$studyId=@{history=0;invalidation=1;profile=2;guard=3;radial=4}[$Study]
if($TraceEndpoints -and $Mode -notin 'smoke','stress','offset'){throw 'Tracing needs synthetic masks'}
function Invoke-Checked([string]$Program,[string[]]$Options){
    & $Program @Options
    if($LASTEXITCODE){throw "$Program failed ($LASTEXITCODE)"}
}
if(!$ReuseBuild){
    $src=Get-Content -Raw -Encoding utf8 "$repo/frayxel/midpoint.hlsl"
    $helper=Get-Content -Raw -Encoding utf8 "$PSScriptRoot/history.hlsli"
    $anchor='float4 composeColor(uint2 id) {'
    $target='rgb = resolveBorder(id, rgb, a.f1.z, a.f1.y);'
    foreach($key in $anchor,$target){
        if($src.Split([string[]]@($key),[StringSplitOptions]::None).Count -ne 2){throw "Recheck $key"}
    }
    $src=$src.Replace($anchor,$helper+"`n"+$anchor).Replace($target,$target+"`n#if HISTORY_MODE > 0`n        rgb = withHistory(id,rgb,a,b,residual,miss);`n#endif")
    $src | Set-Content "$Out/compose.hlsl" -Encoding utf8NoBOM
    $rgb=@('/nologo','/T','cs_5_0','/O3','/E','packRgb','/DFX_RANKED_FLOW=1','/DFX_AUTO_CUT=1','/DFX_FLOW_ONLY=1','/DFX_PACK_RGB=1')
    if($studyId){$rgb+=@("/DFX_INVALIDATION=$studyId",'/I',$PSScriptRoot)}
    if($TraceEndpoints){$rgb+='/DFX_TRACK_ENDPOINTS=1'}
    foreach($i in 0,1,2,3,4){
        Invoke-Checked $Fxc ($rgb+@("/DHISTORY_MODE=$i",'/Fo',"$Out/$i.cso","$Out/compose.hlsl"))
        Invoke-Checked $Fxc ($rgb+@("/DHISTORY_MODE=$i",'/DFX_TIMED=1','/DFX_TIMED_PAIR=1','/Fo',"$Out/$i.pair","$Out/compose.hlsl"))
    }
    $extra=Get-Content -Raw -Encoding utf8 "$PSScriptRoot/../../rail_edges092/local/extras.cpp"
    $extra=$extra.Substring($extra.IndexOf('Input layers('))
    $extra=$extra.Substring(0,$extra.IndexOf('void stressCases('))
    $extra=$extra.Replace('Input layers(','Input crossed(').Replace('.6*in.width-.65*t*velocity','46.-.65*t*velocity').Replace('x<96 && y>135','x>=in.width-96 && y>135')
    $extra | Set-Content "$Out/crossed.h" -Encoding utf8NoBOM
    Invoke-Checked cmake @('-S',$PSScriptRoot,'-B',"$Out/build",'-A','x64',"-DBUNDLE=$Bundle","-DTRACK_ENDPOINTS=$($TraceEndpoints.IsPresent)")
    Invoke-Checked cmake @('--build',"$Out/build",'--config','Release')
    $studyId | Set-Content "$Out/invalidation.txt"
    [int]$TraceEndpoints.IsPresent | Set-Content "$Out/trace.txt"
}
if([int](Get-Content "$Out/invalidation.txt") -ne $studyId){throw "Rebuild for this shader set"}
if([int](Get-Content "$Out/trace.txt") -ne [int]$TraceEndpoints.IsPresent){throw "Rebuild for tracing"}
if($Mode -in 'marked','sequence','stress','offset'){& "$PSScriptRoot/../../rail_edges092/decode.ps1" $repo $Out $Ffmpeg}
foreach($t in 0,2){
    Invoke-Checked "$Out/build/Release/temporal.exe" @($Adapter,$t,"$repo/build",$Out,$Mode)
}
Invoke-Checked node @("$PSScriptRoot/audit.mjs",$Out,$Mode)

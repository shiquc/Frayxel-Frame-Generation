param(
    [Parameter(Mandatory)][string]$Bundle,
    [Parameter(Mandatory)][string]$Out,
    [int]$Adapter=1,
    [string]$Fxc='fxc.exe',
    [string]$Ffmpeg='ffmpeg.exe',
    [ValidateSet('smoke','all','general','time','cross')][string]$Mode='all',
    [ValidateSet('profiles','paths')][string]$Family='profiles',
    [string]$Cache,
    [switch]$ReuseBuild
)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$Bundle=(Resolve-Path $Bundle).Path
$Out=(New-Item -ItemType Directory -Force -Path $Out).FullName
if(!$Cache){$Cache=Join-Path $Out 'cache'}
$Cache=(New-Item -ItemType Directory -Force -Path $Cache).FullName
$Out=(New-Item -ItemType Directory -Force -Path (Join-Path $Out $Family)).FullName
function Invoke-Checked([string]$Program,[string[]]$Options){
    & $Program @Options
    if($LASTEXITCODE){throw "$Program failed ($LASTEXITCODE)"}
}
function Edit-Once([string]$Source,[string]$Anchor,[string]$Value){
    if($Source.Split([string[]]@($Anchor),[StringSplitOptions]::None).Count -ne 2){throw "Check code anchor $Anchor"}
    return $Source.Replace($Anchor,$Value)
}
if(!$ReuseBuild){
    # Use the same analytic rail and coverage test as the original experiment.
    $layer=Get-Content -Raw -Encoding utf8 "$PSScriptRoot/../../rail_edges092/local/extras.cpp"
    $layer=$layer.Substring($layer.IndexOf('Input layers('))
    $layer=$layer.Substring(0,$layer.IndexOf('void stressCases('))
    $layer=Edit-Once $layer 'Input layers(int n,int style,double velocity,' 'Input shifted(int n,int style,double velocity,bool right,'
    $layer=Edit-Once $layer '.6*in.width-.65*t*velocity' '(right?in.width-46.:46.)-.65*t*velocity'
    $layer=Edit-Once $layer 'x<96 && y>135' '(right?x<96:x>=in.width-96) && y>135'
    $layer=Edit-Once $layer '(y+320)*video->width+x+560' '(y+400)*video->width+x+760'
    $layer=Edit-Once $layer 'at(24+frame)' 'at(69+frame)'
    $layer | Set-Content "$Out/shifted.h" -Encoding utf8NoBOM
    $src=Get-Content -Raw -Encoding utf8 "$repo/native/gpu.cpp"
    $hook='    void prepare(const uint8_t* a, const uint8_t* b, bool timed,'
    $src=Edit-Once $src $hook ("#include `"sidecar.h`"`n"+$hook)
    $anchor='estimateFlow(io.a.srv.Get(), io.b.srv.Get(), flowOnly, training);'
    $src=Edit-Once $src $anchor ($anchor+"`n        if(dualPass)buildAlternate(w,frames->levels.front().height);")
    $src | Set-Content "$Out/gpu.cpp" -Encoding utf8NoBOM
    $src=Get-Content -Raw -Encoding utf8 "$repo/frayxel/midpoint.hlsl"
    $paths=$Family -eq 'paths'
    $helper=if($paths){Get-Content -Raw -Encoding utf8 "$PSScriptRoot/paths.hlsli"}else{Get-Content -Raw -Encoding utf8 "$PSScriptRoot/dual.hlsli"}
    $anchor='float4 composeColor(uint2 id) {'
    $src=Edit-Once $src $anchor ($helper+"`n"+$anchor)
    $anchor='rgb = resolveBorder(id, rgb, a.f1.z, a.f1.y);'
    $call=if($paths){'choosePath(id,rgb,a,b,miss)'}else{'layerSample(id,rgb,residual,a.f1.z,a.f1.y,miss)'}
    $src=Edit-Once $src $anchor ($anchor+"`n#if DUAL_MODE > 0`n        rgb = $call;`n#endif")
    $src | Set-Content "$Out/compose.hlsl" -Encoding utf8NoBOM
    $flags=@('/nologo','/T','cs_5_0','/O3')
    Invoke-Checked $Fxc ($flags+@('/E','main','/Fo',"$Out/profiles.cso","$PSScriptRoot/profiles.hlsl"))
    $rgb=$flags+@('/E','packRgb','/DFX_RANKED_FLOW=1','/DFX_AUTO_CUT=1','/DFX_FLOW_ONLY=1','/DFX_PACK_RGB=1')
    foreach($i in 0,1,2,3){
        Invoke-Checked $Fxc ($rgb+@("/DDUAL_MODE=$i",'/Fo',"$Out/$i.rgb","$Out/compose.hlsl"))
        Invoke-Checked $Fxc ($rgb+@("/DDUAL_MODE=$i",'/DFX_TIMED=1','/DFX_TIMED_PAIR=1','/Fo',"$Out/$i.pair","$Out/compose.hlsl"))
    }
    Invoke-Checked cmake @('-S',$PSScriptRoot,'-B',"$Out/build",'-A','x64',"-DBUNDLE=$Bundle","-DPROBE=$Out","-DTWO_PATHS=$paths")
    Invoke-Checked cmake @('--build',"$Out/build",'--config','Release')
}
if($Mode -in 'all','cross'){& "$PSScriptRoot/../../rail_edges092/decode.ps1" $repo $Cache $Ffmpeg}
foreach($t in 0,2){
    Invoke-Checked "$Out/build/Release/dual.exe" @($Adapter,$t,"$repo/build",$Out,$Mode,$Cache)
}
Invoke-Checked node @("$PSScriptRoot/audit.mjs",$Out,$Mode)

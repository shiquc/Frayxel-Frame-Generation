# Reuse the six previous views, with an optional 168 x 82 detail on the left.
param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Light,[int]$Adapter=1)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
& "$Out/probe/Release/check.exe" pictures $Adapter 0 "$repo/build" "$Out/pictures.csv" $Light "$Out/economy.cso"
if($LASTEXITCODE){throw 'pictures'}
$js=Get-Content "$PSScriptRoot/../local/light/inspect.mjs" -Raw
$js=$js.Replace('light-pictures.csv','pictures.csv').Replace('第三轮 · 周期性与反向光流','第四轮 · 单侧采样与边界容差').Replace('第二轮 · 局部亮度保护','第三轮 · 周期性与反向光流').Replace('第三轮在评分区','第四轮在评分区').Replace('亮色粗栏 · 本轮退步','亮色粗栏 · 木栏背景').Replace('街道背景 · 新增回归','亮色粗栏 · 街道背景').Replace('密集细栏 · 上轮最差','密集细栏 · 木栏背景')
$js=$js.Replace('仅突出评分区域</label>', '仅突出评分区域</label><label id="mag"><input type="checkbox" id="zoom" checked> 放大左边缘</label>').Replace('async function draw(){', 'pick.selectedIndex=2; async function draw(){').Replace("['pick','mode','mask']","['pick','mode','mask','zoom']").Replace('ctx.putImageData(img,0,0);',@"
  const zoom=document.getElementById('zoom').checked && r.style>=0;
  document.getElementById('mag').hidden=r.style<0;
  if(zoom){
    el.width=168;el.height=82;
    ctx.putImageData(img,0,-161);
  }else ctx.putImageData(img,0,0);
"@).Replace('个像素'';','个像素。分数按完整评分区计算。'';')
$js|Set-Content "$Out/review.mjs" -Encoding utf8NoBOM
Push-Location $Out
try{
    node review.mjs
    if($LASTEXITCODE){throw 'generation'}
}finally{Pop-Location}

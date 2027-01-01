# Run after loading variants.ps1 and stability.ps1
$insert=Get-Content "$PSScriptRoot/one_side.hlsli" -Raw
$target='float2 speed = float2(dot(v.xy,axis)'
if(!$mid.Contains($target)){throw 'Missing resolveBorder'}
$guarded=$precise.Replace($condition,$signal)
$combo=$guarded.Replace($target,"$insert`n    $target")
Write-Fusion 'limited' $mid.Replace($target,"$insert`n    $target")
Write-Fusion 'combined' $combo
Write-Backend 'combined' $combo
Write-Fusion 'guardOnly' $guarded
foreach($entry in 'correctLines','lineConsensus') {
    $suffix=if($entry -eq 'correctLines'){'cso'}else{'consensus.cso'}
    & $Fxc /nologo /O3 /WX /T cs_5_0 /E $entry /Fo "$Out/guardOnly.$suffix" "$repo/frayxel/line_flow.hlsl"
    if($LASTEXITCODE){throw 'baseline'}
}
foreach($entry in 'correctLines','lineConsensus'){
    $name=if($entry -eq 'correctLines'){'line_correct'}else{'line_consensus'}
    $opts=@('-T','cs_6_0','-E',$entry,'-DFX_RAIL_LIGHT=1','-DFX_FOUR_SRVS=1')
    & $Dxc @opts -Fo "$Out/$name.dxil" "$PSScriptRoot/../candidate.hlsl"
    if($LASTEXITCODE){throw $entry}
    & $Dxc @opts -spirv '-fspv-target-env=vulkan1.1' -fvk-t-shift 1 0 -fvk-s-shift 5 0 -fvk-u-shift 6 0 -Fo "$Out/$name.spv" "$PSScriptRoot/../candidate.hlsl"
    if($LASTEXITCODE){throw $entry}
}

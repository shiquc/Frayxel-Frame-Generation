# Run after loading variants.ps1
$wide=$inside.Replace('any(p < 0) || any(p > float2(size) - 1)','any(p < -0.0001f) || any(p > float2(size) - 1.f + 0.0001f)')
$condition='any(a.rgb != raw) || any(b.rgb != raw)'
$signal='any(max(abs(a.rgb-raw),abs(b.rgb-raw)) > 1.e-6f)'
$precise=$inside.Replace('    float2 start = p + distanceToSource','    precise float2 start = p + distanceToSource')
$stable=$wide.Replace($condition,$signal)
Write-Backend 'quiet' $mid.Replace($condition,$signal)
Write-Backend 'tolerant' $stable
Write-Backend 'round' $precise.Replace($condition,$signal)
Write-Fusion 'tolerant' $stable
Write-Fusion 'round' $precise.Replace($condition,$signal)

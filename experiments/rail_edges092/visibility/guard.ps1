# Run after dot sourcing variants.ps1
$both=$inside.Replace('    float2 start = p + distanceToSource','    precise float2 start = p + distanceToSource')
$project=$both.Replace('    float2 next = p -','    precise float2 next = p -').Replace('    float2 q = p -','    precise float2 q = p -').Replace('float2 opposite;', 'precise float2 opposite;')
$wide=$inside.Replace('any(p < 0) || any(p > float2(size) - 1)','any(p < -0.0001f) || any(p > float2(size) - 1.f + 0.0001f)')
Write-Backend 'both' $both
Write-Backend 'project' $project
Write-Backend 'wide' $wide
Write-Backend 'fenced' ($project.Replace('any(p < 0) || any(p > float2(size) - 1)','any(p < -0.0001f) || any(p > float2(size) - 1.f + 0.0001f)'))

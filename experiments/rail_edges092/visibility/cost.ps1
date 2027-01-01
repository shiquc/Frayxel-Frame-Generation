# Run after stability.ps1 and final.ps1. Compare an epsilon with precise start.
foreach($ext in 'packed','pair'){
    Copy-Item "$Out/tolerant.$ext" "$Out/epsilon.$ext"
}
foreach($ext in 'cso','consensus.cso'){
    Copy-Item "$Out/guardOnly.$ext" "$Out/epsilon.$ext"
}
$alt=$stable.Replace($target,"$insert`n    $target")
Write-Fusion 'economy' $alt
Write-Backend 'economy' $alt
foreach($t in 0,2){
    foreach($task in 'time','active','focus','spot'){
        $tool=switch($task){'time'{'bench'};'active'{'active'};'focus'{'check'};'spot'{'real'}}
        $mode=if($task -eq 'active'){'time'}else{$task}
        $data=if($task -in 'time','spot'){"$repo/build"}else{$Out}
        & "$Out/probe/Release/$tool.exe" $mode 1 $t $data "$Out/cost-$task$t.csv" "$Out/epsilon.cso" "$Out/economy.cso"
        if($LASTEXITCODE){throw $task}
    }
}

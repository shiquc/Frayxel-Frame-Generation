param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Bundle)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
Push-Location $Out
try {
    foreach($card in 0,1){
        node "$PSScriptRoot/compare.mjs" $Bundle $card "cost-api$card.csv" tolerant economy
        if($LASTEXITCODE){throw 'compare'}
    }
} finally {Pop-Location}
foreach($t in 0,2){
    foreach($task in 'shift','fresh','reserve','masked','stress'){
        $tool=if($task -eq 'stress'){'bench'}else{'check'}
        $data=if($task -eq 'stress'){"$repo/build"}else{$Out}
        & "$Out/probe/Release/$tool.exe" $task 1 $t $data "$Out/cost-$task$t.csv" "$Out/epsilon.cso" "$Out/economy.cso"
        if($LASTEXITCODE){throw $task}
    }
}

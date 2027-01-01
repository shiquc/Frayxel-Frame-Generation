param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Light,[int]$Adapter=1,[switch]$Timing)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path "$PSScriptRoot/../../..").Path
$bin="$Out/probe/Release"
foreach($tier in 0,2) {
    $modes=if($Timing){'time'}else{'focus','shift','spot','masked','reserve','fresh','stress'}
    foreach($mode in $modes){
        $tool=switch($mode){'spot'{'real'};'stress'{'bench'};'time'{'bench'};default{'check'}}
        $data=if($tool -eq 'check'){$Out}else{"$repo/build"}
        $argsList=@($Light,"$Out/guardOnly.cso","$Out/combined.cso")
        if($mode -in 'spot','focus'){$argsList+="$Out/limited.cso"}
        if($mode -eq 'time'){$argsList=@("$Out/guardOnly.cso","$Out/combined.cso")}
        $csv="$Out/final-$mode$tier.csv"
        & "$bin/$tool.exe" $mode $Adapter $tier $data $csv @argsList
        if($LASTEXITCODE){throw "Failed $mode$tier"}
        if(!$Timing){
            node "$PSScriptRoot/scores.mjs" $csv
            if($LASTEXITCODE){throw "Invalid measurements for $mode$tier"}
        }
    }
}

param([string]$Repo,[string]$Out,[string]$Ffmpeg='ffmpeg.exe')
$ErrorActionPreference='Stop'
$ids='f126878_532','c374417_420','s196949_670','c191705_390','s196949_1300','c374417_870','c191705_654','s207921_1160','c96281_900'
foreach($id in $ids) {
    $name,$start=$id.Split('_')
    $file=@(Get-ChildItem "$Repo/runs/showcase_dev5" -Filter "$name.h264" -Recurse -File)
    if($file.Count -ne 1){throw "Need original $name"}
    $hash=(Get-FileHash -LiteralPath $file[0].FullName).Hash
    $matchesInTable=@(Get-Content "$Repo/experiments/game_library/tested.csv" | Where-Object {$_ -match $hash -and $_ -match "\b$start\+120\b"})
    if(!$matchesInTable){throw "Check recording and range $id"}
    $screen=Join-Path $Out "$id.rgb"
    if(Test-Path $screen){
        if((Get-Item $screen).Length -eq 752716800){continue}
        throw "Incomplete $screen"
    }
    & $Ffmpeg -nostdin -v error -threads 3 -i $file[0].FullName -vf "trim=start_frame=$start" -vsync 0 -frames:v 121 -pix_fmt rgb24 -f rawvideo $screen
    if($LASTEXITCODE -or (Get-Item $screen).Length -ne 752716800){throw "Decode failed $id"}
    Write-Output "$id decoded"
}

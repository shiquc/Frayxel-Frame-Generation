param([Parameter(Mandatory)][string]$Folder)
Add-Type -AssemblyName System.Drawing
$sheet=[Drawing.Bitmap]::new(1344,930)
$g=[Drawing.Graphics]::FromImage($sheet)
$g.Clear([Drawing.ColorTranslator]::FromHtml('#101820'))
$g.TextRenderingHint='AntiAliasGridFit'
$g.InterpolationMode='NearestNeighbor'
$g.PixelOffsetMode='Half'
function Write-CenterLabel($s,$x,$y,$size,$color='#F3F6FA') {
    $font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($color))
    $g.DrawString($s,$font,$brush,$x,$y)
    $brush.Dispose()
    $font.Dispose()
}
Write-CenterLabel '采样中心对照    /    5 倍放大' 20 14 27
Write-CenterLabel 'D3D11    /    标准档    /    T600' 985 19 19 '#b2c4d1'
Write-CenterLabel '真实中间帧' 20 65 22
Write-CenterLabel '原版 v0.8.4' 348 65 22
Write-CenterLabel '半像素偏移' 676 65 22
Write-CenterLabel '双中心补采' 1004 65 22
$y=105
foreach($row in @(@('v10035-114-2-1-half-plus','无畏契约  ·  2×  ·  第 114 帧',20,13),@('7-272-4-2-half-plus','WWE  ·  4×  ·  第 274 帧',43,28),@('p131371-1132-4-2-half-minus','绝地求生  ·  4×  ·  第 1132 帧',0,9))){
    $im=[Drawing.Bitmap]::new((Join-Path $Folder ('crops/'+$row[0]+'.png')))
    Write-CenterLabel $row[1] 20 ($y+205) 18 '#b2c4d1'
    for($i=0;$i -lt 4;$i++){
        $rect=[Drawing.Rectangle]::new((20+328*$i),$y,320,200)
        $g.DrawImage($im,$rect,($i*128+$row[2]),$row[3],64,40,[Drawing.GraphicsUnit]::Pixel)
        if($i -gt 0){
            $e=0
            for ($j=$row[3];$j -lt $row[3]+40;$j++){
                for ($x=$row[2];$x -lt $row[2]+64;$x++){
                    $r=$im.GetPixel($x,$j)
                    $a=$im.GetPixel(($x+128*$i),$j)
                    $e+=[math]::Abs($r.R-$a.R)+[math]::Abs($r.G-$a.G)+[math]::Abs($r.B-$a.B)
                }
            }
            $col='#b2c4d1'
            if ($i -eq 1) {$orig=$e} elseif($e -lt $orig){$col='#51dfb8'} elseif($e -gt $orig){$col='#ff936d'}
            Write-CenterLabel ('局部误差   {0:N2}' -f ($e/7680)) (20+328*$i) ($y+205) 18 $col
        }
    }
    $im.Dispose()
    $y+=254
}
Write-CenterLabel '局部误差为图中 64 × 40 区域的 RGB 平均绝对误差，越低越好。所选区域用于观察差异。' 20 884 18 '#b2c4d1'
$g.Dispose()
$sheet.Save((Join-Path $Folder 'compare.png'),[Drawing.Imaging.ImageFormat]::Png)
$sheet.Dispose()

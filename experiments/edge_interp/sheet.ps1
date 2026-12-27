param([Parameter(Mandatory)][string]$Folder)
Add-Type -AssemblyName System.Drawing
$sheet=[Drawing.Bitmap]::new(1320,865)
$g=[Drawing.Graphics]::FromImage($sheet)
$g.Clear([Drawing.ColorTranslator]::FromHtml('#101820'))
$g.TextRenderingHint='AntiAliasGridFit'
$g.InterpolationMode='NearestNeighbor'
$g.PixelOffsetMode='Half'
function Write-EdgeText($s,$x,$y,$size,$color='#F3F6FA') {
    $font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($color))
    $g.DrawString($s,$font,$brush,$x,$y)
    $brush.Dispose()
    $font.Dispose()
}
Write-EdgeText '运动边界插值    /    局部放大' 21 14 27
Write-EdgeText 'D3D11    /    标准档    /    T600' 972 19 19 '#b2c4d1'
Write-EdgeText '真实中间帧' 21 64 21
Write-EdgeText '原版 v0.8.4' 341 64 21
Write-EdgeText '实验版' 661 64 21
Write-EdgeText '误差变化' 981 64 21
$y=103
foreach($row in @(@('p171636-1024-2-1-plus','绝地求生    /    2×    /    第 1024 帧'),@('mcl-1848-4-3-plus','我的世界    /    4×    /    第 1849 帧'),@('7-196-4-2-minus','WWE    /    4×    /    第 198 帧'))){
    $im=[Drawing.Bitmap]::new((Join-Path $Folder ('crops/'+$row[0]+'.png')))
    $map=[Drawing.Bitmap]::new(128,80)
    for ($j=0;$j -lt 80;$j++){
        for ($x=0;$x -lt 128;$x++){
            $r=$im.GetPixel($x,$j)
            $a=$im.GetPixel(($x+128),$j)
            $b=$im.GetPixel(($x+256),$j)
            $diff=[math]::Abs($r.R-$a.R)+[math]::Abs($r.G-$a.G)+[math]::Abs($r.B-$a.B)-[math]::Abs($r.R-$b.R)-[math]::Abs($r.G-$b.G)-[math]::Abs($r.B-$b.B)
            $value=[int](($r.R+$r.G+$r.B)/14)+16
            $col=[Drawing.Color]::FromArgb($value,$value+6,$value+10)
            if($diff -gt 24){$col=[Drawing.Color]::FromArgb(65,244,181)}
            if($diff -lt -24){$col=[Drawing.Color]::FromArgb(255,126,83)}
            $map.SetPixel($x,$j,$col)
        }
    }
    for($i=0;$i -lt 3;$i++){
        $rect=[Drawing.Rectangle]::new((21+320*$i),$y,312,195)
        $g.DrawImage($im,$rect,($i*128),0,128,80,[Drawing.GraphicsUnit]::Pixel)
    }
    $g.DrawImage($map,981,$y,312,195)
    $im.Dispose()
    $map.Dispose()
    Write-EdgeText $row[1] 21 ($y+198) 18 '#b2c4d1'
    $y+=236
}
Write-EdgeText '右列只标出 RGB 平均绝对误差变化超过 8 色阶的像素' 21 815 19 '#b2c4d1'
Write-EdgeText '■  改善' 990 817 19 '#41f4b5'
Write-EdgeText '■  退步' 1148 817 19 '#ff7e53'
$g.Dispose()
$sheet.Save((Join-Path $Folder 'compare.png'),[Drawing.Imaging.ImageFormat]::Png)
$sheet.Dispose()

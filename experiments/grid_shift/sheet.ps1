param([Parameter(Mandatory)][string]$Folder)
Add-Type -AssemblyName System.Drawing
$sheet=[Drawing.Bitmap]::new(1352,906)
$g=[Drawing.Graphics]::FromImage($sheet)
$g.Clear([Drawing.ColorTranslator]::FromHtml('#101820'))
$g.TextRenderingHint='AntiAliasGridFit'
$g.InterpolationMode='NearestNeighbor'
$g.PixelOffsetMode='Half'
function Write-GridLabel($s,$x,$y,$size,$color='#F3F6FA') {
    $font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($color))
    $g.DrawString($s,$font,$brush,$x,$y)
    $brush.Dispose()
    $font.Dispose()
}
Write-GridLabel '同一对输入，整体右移 1 像素' 28 14 29
Write-GridLabel 'v0.8.4    /    标准档    /    2×    /    T600' 936 20 20 '#b2c4d1'
Write-GridLabel '真实中间帧' 28 71 22
Write-GridLabel '原位插帧' 352 71 22
Write-GridLabel '右移后插帧，再移回' 676 71 22
Write-GridLabel '两次插帧的差异' 1000 71 22
$y=110
foreach($row in @(@('mcp-2296','我的世界    /    第 2296 帧'),@('jin-14160','鸣潮    /    第 14160 帧'),@('v10035-122','无畏契约    /    第 122 帧'))){
    $im=[Drawing.Image]::FromFile((Join-Path $Folder ('detail/'+$row[0]+'-map.png')))
    for($i=0;$i -lt 4;$i++){
        $rect=[Drawing.Rectangle]::new((28+324*$i),$y,320,200)
        $g.DrawImage($im,$rect,($i*128),0,128,80,[Drawing.GraphicsUnit]::Pixel)
    }
    $im.Dispose()
    Write-GridLabel $row[1] 28 ($y+6+200) 19 '#b2c4d1'
    $y+=248
}
Write-GridLabel '差异取 RGB 最大通道差值，单位为色阶' 28 854 19 '#b2c4d1'
Write-GridLabel '■  9～32' 1010 854 19 '#3dc3c1'
Write-GridLabel '■  超过 32' 1174 854 19 '#ffaa5c'
$g.Dispose()
$sheet.Save((Join-Path $Folder 'compare.png'),[Drawing.Imaging.ImageFormat]::Png)
$sheet.Dispose()

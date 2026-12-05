param([Parameter(Mandatory=$true)][string]$Directory)
# These flat diagrams supply an independent, filled package surface without a drawn outline.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
function Draw-Surface($name, $scale, $offset, $left, $width, $caption, $outside, $backgroundOnly, $covered) {
    $bmp=[Drawing.Bitmap]::new([int](1600*$scale),[int](900*$scale))
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.ScaleTransform($scale,$scale)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $body=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(231,232,235))
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $key=[Drawing.Font]::new('SimHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $num=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $edge=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,3)
    $ink=[Drawing.Brushes]::Black
    $top=145
    if ($backgroundOnly) { $top=18 }
    $g.FillRectangle($body,$left,$top,$width,(810-$top))
    $g.DrawString('包装资料',$font,$ink,($left+55),45)
    $g.DrawString('外包装',$key,$ink,($left+48),180)
    $x=$left+220+$offset
    if($outside) { $x=$left+$width+28 }
    $y=310+$offset
    $g.FillRectangle([Drawing.Brushes]::White,$x,$y,565,342)
    $g.DrawRectangle($edge,$x,$y,565,342)
    $g.DrawString('型号： XR482',$font,$ink,($x+18),($y+16))
    $g.DrawString('材料编号：',$font,$ink,($x+18),($y+85))
    $g.DrawString('QLAB-582346',$num,$ink,($x+194),($y+86))
    $g.DrawString('记录状态： 有效',$font,$ink,($x+18),($y+155))
    $g.DrawString($caption,$key,$ink,($x+18),($y+225))
    if ($covered) {
        # A solid patch straddles the actual boundary; its continuation is hidden.
        $g.FillRectangle([Drawing.Brushes]::Gray,($left-24),400,72,125)
    }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $edge.Dispose(); $body.Dispose(); $font.Dispose(); $num.Dispose(); $key.Dispose(); $g.Dispose(); $bmp.Dispose()
}
Draw-Surface 'adhesive' 1 0 62 1406 '外包装粘贴标签' $false $false $false
Draw-Surface 'printed' 1.2 63 140 1338 '外包装印制标签' $false $false $false
Draw-Surface 'off-surface' 1 0 40 900 '外包装粘贴标签' $true $false $false
Draw-Surface 'page-border' 1 0 62 1406 '外包装粘贴标签' $false $true $false
Draw-Surface 'edge-covered' 1 0 62 1406 '外包装粘贴标签' $false $false $true

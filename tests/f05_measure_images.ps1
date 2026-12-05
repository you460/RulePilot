param([Parameter(Mandatory)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$ink=[Drawing.Brushes]::Black
$font=[Drawing.Font]::new('Arial',29,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
function Begin-Page {
    $script:bitmap=[Drawing.Bitmap]::new(780,490)
    $script:g=[Drawing.Graphics]::FromImage($bitmap)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::SingleBitPerPixelGridFit
}
function Frame($x,$y,$width,$height) {
    foreach($i in 0,1){$g.DrawRectangle([Drawing.Pens]::Black,$x+$i,$y+$i,$width-1-2*$i,$height-1-2*$i)}
}
function End-Page($name) {
    $bitmap.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bitmap.Dispose()
}
foreach($kind in 'blue','yellow','both','neutral','outside','occluded','unframed','empty'){
    Begin-Page
    if($kind -ne 'unframed'){Frame 70 85 620 300}
    $g.DrawString('PACKAGE MARKS',$font,$ink,110,104)
    if($kind -in 'blue','both','occluded','unframed'){$g.FillEllipse([Drawing.Brushes]::Blue,190,210,46,46)}
    if($kind -in 'yellow','both','outside'){$g.FillEllipse([Drawing.Brushes]::Gold,350,200,40,40)}
    if($kind -eq 'neutral'){$g.FillEllipse([Drawing.Brushes]::DimGray,350,200,40,40)}
    if($kind -in 'outside','empty'){$g.FillEllipse([Drawing.Brushes]::Blue,720,215,40,40)}
    if($kind -eq 'occluded'){$g.FillRectangle([Drawing.Brushes]::Gray,202,200,60,68)}
    End-Page $kind
}
# Measure this font's actual glyph ink, choosing an even height for the equality pair.
foreach($size in 48..58){
    Begin-Page
    $modelFont=[Drawing.Font]::new('Arial',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawString('TEXT',$modelFont,$ink,270,258)
    $ys=@(for($y=245;$y -lt 360;$y++){for($x=310;$x -lt 440;$x++){if($bitmap.GetPixel($x,$y).R -lt 128){$y;break}}})
    $charHeight=$ys[-1]-$ys[0]+1
    $g.Dispose()
    $bitmap.Dispose()
    if($charHeight % 2 -eq 0){break}
    $modelFont.Dispose()
}
if($charHeight % 2){throw 'No even reference glyph height'}
$badgeFont=[Drawing.Font]::new('Microsoft YaHei',30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
foreach($kind in 'equal','lower','higher','split','masked','unbounded','tilted'){
    Begin-Page
    $height=[int](1.5*$charHeight)
    if($kind -eq 'lower'){$height-=1}
    if($kind -eq 'higher'){$height+=1}
    if($kind -eq 'split'){Frame 90 80 570 140; Frame 90 232 570 142}
    elseif($kind -ne 'unbounded'){Frame 90 80 570 294}
    if($kind -eq 'tilted'){$g.RotateTransform(5)}
    Frame 175 118 245 $height
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('练习标志',$badgeFont,$ink,191,123)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::SingleBitPerPixelGridFit
    $g.DrawString('MODEL:',$font,$ink,130,270)
    $g.DrawString('TEXT',$modelFont,$ink,270,258)
    if($kind -eq 'masked'){$g.FillRectangle([Drawing.Brushes]::Gray,324,258,86,49)}
    End-Page $kind
}
$modelFont.Dispose()
$badgeFont.Dispose()
$font.Dispose()

param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$font = [Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$caption = [Drawing.Font]::new('SimHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$number = [Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$ink = [Drawing.Brushes]::Black
$outline = [Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,3)
$cord = [Drawing.Pen]::new([Drawing.Color]::Black,5)
function Draw-Scene($name, $nested, $hint, $joint) {
    $im = [Drawing.Bitmap]::new(1560,850)
    $g = [Drawing.Graphics]::FromImage($im)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('包装资料', $font,$ink,776,32)
    $boxWidth = if($nested){1430}else{485}
    $g.DrawRectangle($outline,55,135,$boxWidth,615)
    $g.DrawString('外包装',$caption,$ink,83,150)
    $g.DrawRectangle($outline,756,250,640,350)
    $y = 268
    foreach($line in @('型号： XR482','材料编号： QLAB-582346','记录状态： 有效',$hint)) {
        $face = if($line -eq $hint){$caption}else{$font}
        if ($line.StartsWith('材料编号')) {
            $g.DrawString('材料编号：',$font,$ink,776,$y)
            $g.DrawString('QLAB-582346',$number,$ink,950,$y+1)
        } else {
            $g.DrawString($line,$face,$ink,776,$y)
        }
        $y+=72
    }
    if($joint -in @('attached','covered')) {
        $g.DrawLine($cord,540,477,756,457)
    }
    if($joint -eq 'covered') {
        $g.FillRectangle([Drawing.Brushes]::Gray,613,437,72,59)
    }
    if($joint -eq 'detached') {
        $g.DrawLine($cord,540,467,606,467)
        $g.DrawLine($cord,684,467,756,467)
        # Both free ends have visible terminal knots and a clear gap.
        $g.FillEllipse($ink,601,460,15,15)
        $g.FillEllipse($ink,674,460,15,15)
    }
    $im.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $im.Dispose()
}
Draw-Scene 'attached' $false '附签' 'attached'
Draw-Scene 'detached' $false '附签' 'detached'
Draw-Scene 'covered' $false '附签' 'covered'
Draw-Scene 'onbox' $true '外包装粘贴标签' 'none'
Draw-Scene 'outside' $false '外包装粘贴标签' 'none'
$number.Dispose(); $caption.Dispose(); $font.Dispose(); $outline.Dispose(); $cord.Dispose()

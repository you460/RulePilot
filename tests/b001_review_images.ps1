param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font = [Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$digits = [Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$edge = [Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,3)
foreach ($name in 'closed','covered','model-visible','void-mark','open-edge','text-only') {
    $bmp=[Drawing.Bitmap]::new(1280,800)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('包装资料',$font,[Drawing.Brushes]::Black,120,45)
    $g.DrawRectangle($edge,102,155,850,216)
    $g.DrawString('材料编号',$font,[Drawing.Brushes]::Black,137,190)
    $g.DrawString('QLAB-582346',$digits,[Drawing.Brushes]::Black,315,191)
    if ($name -eq 'covered') { $g.FillRectangle([Drawing.Brushes]::Gray,150,282,275,42) }
    if ($name -eq 'open-edge') { $g.FillRectangle([Drawing.Brushes]::White,95,270,18,40) }
    if ($name -eq 'void-mark') { $g.DrawString('已作废',$font,[Drawing.Brushes]::Black,138,277) }
    if ($name -in 'model-visible','text-only') { $g.DrawString('型号： XR482',$font,[Drawing.Brushes]::Black,138,254) }
    if ($name -eq 'text-only') { $g.DrawString('外包装粘贴标签',$font,[Drawing.Brushes]::Black,138,304) }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}
$edge.Dispose(); $digits.Dispose(); $font.Dispose()

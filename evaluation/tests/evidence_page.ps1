param([Parameter(Mandatory=$true)][string]$OutFile)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$img = [Drawing.Bitmap]::new(760,360)
$g = [Drawing.Graphics]::FromImage($img)
$font = [Drawing.Font]::new("Microsoft YaHei",34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
try {
  $g.Clear([Drawing.Color]::White)
  $g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $g.DrawString("CODE: 324678",$font,[Drawing.Brushes]::Black,80,36)
  $g.DrawString("CODE: 987654",$font,[Drawing.Brushes]::Black,205,150)
  $g.DrawString("CODE: 765432",$font,[Drawing.Brushes]::Black,80,265)
  $g.FillRectangle([Drawing.Brushes]::LightGray,194,263,145,50)
  $img.Save($OutFile,[Drawing.Imaging.ImageFormat]::Png)
} finally { $font.Dispose(); $g.Dispose(); $img.Dispose() }

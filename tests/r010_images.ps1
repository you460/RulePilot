param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach ($scene in 'normal','swapped','mask-main','mask-compatible','insufficient') {
    $bmp=[Drawing.Bitmap]::new(1280,780)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::WhiteSmoke)
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('OUTER PACKAGE',$font,[Drawing.Brushes]::Black,90,75)
    $g.FillRectangle([Drawing.Brushes]::White,140,205,860,280)
    $g.DrawRectangle([Drawing.Pens]::Black,140,205,860,280)
    $g.DrawRectangle([Drawing.Pens]::Black,141,206,858,278)
    $a=250; $b=365
    if($scene -eq 'swapped'){ $a=365; $b=250 }
    $g.DrawString('主型号： XR402',$font,[Drawing.Brushes]::Black,184,$a)
    $second=if($scene -eq 'insufficient'){'产品名称： 桌面灯'}else{'兼容型号： KT735'}
    $g.DrawString($second,$font,[Drawing.Brushes]::Black,184,$b)
    if($scene -eq 'mask-main'){ $g.FillRectangle([Drawing.Brushes]::Gray,313,$a,154,52) }
    if($scene -eq 'mask-compatible'){ $g.FillRectangle([Drawing.Brushes]::Gray,345,$b,154,52) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

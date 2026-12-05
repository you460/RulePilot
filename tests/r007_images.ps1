param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
foreach ($scene in 'clear','covered','blank','unlocated') {
    $bmp = [Drawing.Bitmap]::new(1200,700)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $font = [Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $ink = [Drawing.Brushes]::Black
    $g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.Clear([Drawing.Color]::White)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,70,70,1050,555)
    $g.DrawString('OUTER PACKAGE',$font,$ink,112,116)
    $g.DrawString('台灯',$font,$ink,112,200)
    $g.FillRectangle([Drawing.Brushes]::White,158,350,800,94)
    $g.DrawRectangle([Drawing.Pens]::Black,158,350,800,94)
    $g.DrawRectangle([Drawing.Pens]::Black,159,351,798,92)
    $keyFont = [Drawing.Font]::new('SimHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawString($(if ($scene -eq 'unlocated') {'系列：'} else {'型号：'}),$keyFont,$ink,187,368)
    $g.DrawString('产品名称： 桌面灯',$font,$ink,187,458)
    if ($scene -in 'covered','clear') {$g.DrawString('XR402',$font,$ink,283,370)}
    $keyFont.Dispose()
    if ($scene -eq 'covered') { $g.FillRectangle([Drawing.Brushes]::Gray,283,368,146,43) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

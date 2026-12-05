param([string]$Destination)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$f=[Drawing.Font]::new('Microsoft YaHei',36,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$idfont=[Drawing.Font]::new('Segoe UI',38,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
foreach($variant in 'inside','outside'){
    $image=[Drawing.Bitmap]::new(1200,710)
    $g=[Drawing.Graphics]::FromImage($image)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::DimGray,100,66,960,378)
    $g.DrawString('包装正面',$f,[Drawing.Brushes]::Black,389,95)
    $y=if($variant -eq 'inside'){231}else{525}
    $g.DrawString('材料编号：',$f,[Drawing.Brushes]::Black,187,$y)
    $g.DrawString('639407',$idfont,[Drawing.Brushes]::Black,436,$y+1)
    $image.Save((Join-Path $Destination ($variant+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $image.Dispose()
}
$f.Dispose()
$idfont.Dispose()

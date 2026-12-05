param([string]$OutputFile)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$b=[Drawing.Bitmap]::new(1140,560)
$g=[Drawing.Graphics]::FromImage($b)
$f=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$g.Clear([Drawing.Color]::White)
$g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.DrawRectangle([Drawing.Pens]::Gray,64,46,988,440)
$g.DrawString('证明文件',$f,[Drawing.Brushes]::Black,128,80)
foreach($row in @(@(202,'KR-573','38 mm'),@(312,'BT-584','46 mm'))){
    $y=$row[0]
    $g.DrawString('型号：',$f,[Drawing.Brushes]::Black,128,$y)
    $g.DrawString($row[1],$f,[Drawing.Brushes]::Black,258,$y)
    $g.DrawString('规格：',$f,[Drawing.Brushes]::Black,508,$y)
    $g.DrawString($row[2],$f,[Drawing.Brushes]::Black,650,$y)
}
$b.Save($OutputFile,[Drawing.Imaging.ImageFormat]::Png)
$f.Dispose()
$g.Dispose()
$b.Dispose()

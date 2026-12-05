param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach ($name in 'ordered','reordered','covered','partial') {
    $bmp=[Drawing.Bitmap]::new(1200,800)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $font=[Drawing.Font]::new('Arial',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,50,50,1080,690)
    $g.DrawString('OUTER PACKAGE',$font,[Drawing.Brushes]::Black,100,90)
    $g.DrawString('Desk lamp kit',$font,[Drawing.Brushes]::Black,100,150)
    $g.FillRectangle([Drawing.Brushes]::White,150,250,820,405)
    foreach ($i in 0,1) { $g.DrawRectangle([Drawing.Pens]::Black,(150+$i),(250+$i),(820-2*$i),(405-2*$i)) }
    $lines=@('COMPONENT MODELS','XR402','KT735','TOTAL 2')
    if($name -eq 'reordered'){ $lines=@('COMPONENT MODELS','KT735','XR402','KT735','TOTAL 3') }
    for($i=0;$i -lt $lines.Count;$i++) { $g.DrawString($lines[$i],$font,[Drawing.Brushes]::Black,200,(280+70*$i)) }
    if($name -eq 'covered'){ $g.FillRectangle([Drawing.Brushes]::Gray,198,419,195,49) }
    if($name -eq 'partial'){ $g.FillRectangle([Drawing.Brushes]::White,115,486,900,220) }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

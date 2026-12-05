param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'clear','blocked','different','hidden-anchor','obscured-key','other-field') {
    $bmp=[Drawing.Bitmap]::new(1200,760)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('OUTER PACKAGE',$font,[Drawing.Brushes]::Black,90,60)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,65,148,1060,540)
    function Frame($x,$y,$w,$h){
        $g.FillRectangle([Drawing.Brushes]::White,$x,$y,$w,$h)
        foreach($i in 0,1){$g.DrawRectangle([Drawing.Pens]::Black,($x+$i),($y+$i),($w-2*$i),($h-2*$i))}
    }
    Frame 156 232 810 219
    $model=if($scene -eq 'different'){'AB708'}else{'XR402'}
    $g.DrawString(('型号： '+$model),$font,[Drawing.Brushes]::Black,190,259)
    $number=if($scene -eq 'different'){'ZX85'}else{'ZX83'}
    $title=if($scene -eq 'other-field'){'批次号： '}else{'材料编号： '}
    $g.DrawString(($title+$number),$font,[Drawing.Brushes]::Black,190,382)
    if($scene -eq 'blocked'){
        $g.FillRectangle([Drawing.Brushes]::White,185,254,440,65)
        $g.DrawString('型号：',$font,[Drawing.Brushes]::Black,190,259)
        $g.FillRectangle([Drawing.Brushes]::Gray,310,256,158,48)
    }
    if($scene -eq 'obscured-key'){ $g.FillRectangle([Drawing.Brushes]::Gray,185,250,285,65) }
    if($scene -eq 'hidden-anchor'){ $g.FillRectangle([Drawing.Brushes]::Gray,350,382,145,46) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

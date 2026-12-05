param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'same','separate','nested','broken','missing','partial','page-only','bare') {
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
    if($scene -in 'nested','page-only','broken'){
        $g.DrawRectangle([Drawing.Pens]::Black,65,148,1060,540)
        $g.DrawRectangle([Drawing.Pens]::Black,66,149,1058,538)
    }
    if($scene -in 'separate','nested'){
        Frame 156 232 810 96
        Frame 156 355 810 96
    }elseif($scene -eq 'bare'){$g.DrawString('OUTER PACKAGE',$font,[Drawing.Brushes]::Black,110,170)}elseif($scene -ne 'page-only'){Frame 156 232 810 219}
    $g.DrawString('型号： XR402',$font,[Drawing.Brushes]::Black,190,259)
    if($scene -ne 'missing'){ $g.DrawString('材料编号： ZX82',$font,[Drawing.Brushes]::Black,190,382) }
    if($scene -eq 'broken'){ $g.FillRectangle([Drawing.Brushes]::Gray,144,304,52,46) }
    if($scene -eq 'partial'){ $g.FillRectangle([Drawing.Brushes]::Gray,179,374,385,63) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

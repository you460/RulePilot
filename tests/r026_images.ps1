param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'inside','open','empty','multiple','outside','covered','clipped','rotated','hollow','no-border'){
    $bmp=[Drawing.Bitmap]::new(840,620)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::WhiteSmoke)
    $font=[Drawing.Font]::new('Microsoft YaHei',26)
    $g.DrawString('包装资料 / 正面',$font,[Drawing.Brushes]::Black,40,22)
    $g.FillRectangle([Drawing.Brushes]::White,70,110,690,440)
    $frame=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $ink=[Drawing.Pen]::new([Drawing.Color]::Black,5)
    $g.DrawRectangle($frame,70,110,690,440)
    $v=if($scene -eq 'rotated'){@([Drawing.Point]::new(197,180),[Drawing.Point]::new(599,248),[Drawing.Point]::new(345,478))}
        else{@([Drawing.Point]::new(390,160),[Drawing.Point]::new(220,472),[Drawing.Point]::new(575,472))}
    if($scene -eq 'no-border'){ $g.DrawString('三角点标',$font,[Drawing.Brushes]::Black,102,132) }
    else{ $g.DrawPolygon($ink,[Drawing.Point[]]$v) }
    if($scene -eq 'open'){ $g.FillRectangle([Drawing.Brushes]::White,302,462,43,18) }
    if($scene -notin 'empty','outside','hollow'){ $g.FillEllipse([Drawing.Brushes]::Black,380,313,23,23) }
    if($scene -eq 'hollow'){ $g.DrawEllipse($ink,380,313,23,23) }
    if($scene -eq 'multiple'){ $g.FillEllipse([Drawing.Brushes]::Black,430,377,19,19) }
    if($scene -eq 'outside'){ $g.FillEllipse([Drawing.Brushes]::Black,235,192,23,23) }
    if($scene -eq 'covered'){ $g.FillRectangle([Drawing.Brushes]::Silver,299,274,74,70) }
    if($scene -eq 'clipped'){ $g.FillRectangle([Drawing.Brushes]::WhiteSmoke,0,100,290,470) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $frame.Dispose(); $ink.Dispose(); $font.Dispose(); $bmp.Dispose()
}

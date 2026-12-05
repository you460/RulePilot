param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$digits=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$edge=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,3)
foreach($scene in 'front-label','front-reordered','front-ocr-disagree','sheet','hangtag','front-blocked'){
    $bmp=[Drawing.Bitmap]::new(1280,800)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $title=if($scene -eq 'sheet'){'包装资料'}else{'包装资料 / 正面'}
    $g.DrawString($title,$font,[Drawing.Brushes]::Black,120,45)
    $x=if($scene -eq 'front-reordered'){226}else{102}
    $height=if($scene -eq "front-ocr-disagree"){225}else{216}
    $g.DrawRectangle($edge,$x,155,850,$height)
    $numberY=if($scene -eq 'front-reordered'){268}else{190}
    $modelY=if($scene -eq 'front-reordered'){190}elseif($scene -eq 'front-ocr-disagree'){268}else{254}
    $g.DrawString('材料编号',$font,[Drawing.Brushes]::Black,($x+35),$numberY)
    $g.DrawString('QLAB-582346',$digits,[Drawing.Brushes]::Black,($x+213),($numberY+1))
    $g.DrawString('型号： XR482',$font,[Drawing.Brushes]::Black,($x+35),$modelY)
    if($scene -eq 'hangtag'){$g.DrawString('附签',$font,[Drawing.Brushes]::Black,($x+36),330)}
    if($scene -eq 'front-blocked'){$g.FillRectangle([Drawing.Brushes]::Gray,($x+130),$modelY,180,48)}
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose();$bmp.Dispose()
}
$edge.Dispose();$digits.Dispose();$font.Dispose()

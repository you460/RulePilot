param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($name in @('front','back','double','hidden-face','hidden-model','batch','serial','both','model','masked','unknown','product')){
    $bmp=[Drawing.Bitmap]::new(1060,700)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $pen=[Drawing.Pen]::new([Drawing.Color]::Black,3)
    $panels=if($name -eq 'double'){2}else{1}
    for($i=0;$i -lt $panels;$i++){
        $x=60+170*$i
        $y=42+315*$i
        $g.DrawRectangle($pen,$x,$y,750,286)
        $caption=if($name -eq 'back' -or $i -eq 1){'包装资料 / 背面'}elseif($name -eq 'product'){'商品本体'}elseif($name -eq 'unknown'){'观察记录'}else{'包装资料 / 正面'}
        $g.DrawString($caption,$font,[Drawing.Brushes]::Black,($x+38),($y+25))
        $field=switch($name){
            'batch' {'批次号 5728'}
            'serial' {'序列号 6832'}
            'both' {'批次号 5728'}
            'masked' {'批次号 5728'}
            'model' {'批次备注： 5728'}
            default {'型号： 3216'}
        }
        $g.DrawString($field,$font,[Drawing.Brushes]::Black,($x+38),($y+129))
        if($name -eq 'both'){$g.DrawString('序列号 6832',$font,[Drawing.Brushes]::Black,($x+38),($y+208))}
        if($name -eq 'hidden-face'){$g.FillRectangle([Drawing.Brushes]::Gray,($x+154),($y+23),180,47)}
        if($name -eq 'hidden-model'){$g.FillRectangle([Drawing.Brushes]::Gray,($x+140),($y+128),146,53)}
        if($name -eq 'masked'){$g.FillRectangle([Drawing.Brushes]::Gray,($x+145),($y+128),146,53)}
    }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $pen.Dispose()
    $font.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

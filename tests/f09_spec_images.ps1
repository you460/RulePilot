param([string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$ascii=[Drawing.Font]::new('Arial',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
function Sheet($scene,$title,$fields){
    $bmp=[Drawing.Bitmap]::new(1020,580)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::DimGray,54,42,883,482)
    $g.DrawString($title,$font,[Drawing.Brushes]::Black,103,65)
    $y=172
    foreach($row in $fields){
        $parts=$row.Split('|')
        if($scene -in 'table','table-conflict','table-only','table-mask'){
            if($parts[0] -eq '型号'){$parts[0]='产品型号';$parts[1]='对应规格'}
            $f=if($parts[0] -eq '产品型号'){$font}else{$ascii}
            $g.DrawString($parts[0],$f,[Drawing.Brushes]::Black,148,$y)
            $g.DrawString($parts[1],$f,[Drawing.Brushes]::Black,557,$y)
        }else{
            $g.DrawString($parts[0],$font,[Drawing.Brushes]::Black,128,$y)
            $g.DrawString($parts[1],$ascii,[Drawing.Brushes]::Black,418,$y+4)
        }
        $y+=86
    }
    if($scene -eq 'table-mask'){$g.FillRectangle([Drawing.Brushes]::Silver,545,244,139,69)}
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
Sheet 'batch20' '包装正面' @('批次号：|00020')
Sheet 'batch30' '包装正面' @('批次号：|30')
Sheet 'batch19' '包装正面' @('批次号：|19')
Sheet 'batch31' '包装正面' @('批次号：|31')
Sheet 'decimal' '包装正面' @('批次号：|25.5')
Sheet 'negative' '包装正面' @('批次号：|-12')
Sheet 'interval' '证明文件' @('批次区间：|[20,30]')
Sheet 'limits' '证明文件' @('下限：|20','上限：|30')
Sheet 'reverse' '证明文件' @('下限：|30','上限：|20')
Sheet 'other' '证明文件' @('数量：|25')
Sheet 'spec-a' '包装正面' @('包装规格：|XL')
Sheet 'spec-b' '包装正面' @('包装规格：|XS')
Sheet 'pkg-only' '包装正面' @('批次号：|20')
Sheet 'table' '证明文件' @('型号|规格','PX42|XL','RX18|XS')
Sheet 'table-conflict' '证明文件' @('型号|规格','PX42|XL','PX42|XS')
Sheet 'table-only' '证明文件' @('型号|规格','RX18|XS')
Sheet 'table-mask' '证明文件' @('型号|规格','PX42|XL','RX18|XS')
Sheet 'inline' '证明文件' @('型号：PX42  规格：XL|','型号：RX18  规格：XS|')
Sheet 'lower-only' '证明文件' @('批次号下限：|20')
Sheet 'upper-only' '证明文件' @('批次号上限：|30')
foreach($variant in 'unit-target','unit-other','unit-joined','unit-proof'){
    $bmp=[Drawing.Bitmap]::new(1140,560)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::Gray,64,46,988,440)
    if($variant -eq 'unit-proof'){
        $g.DrawString('证明文件',$font,[Drawing.Brushes]::Black,128,80)
        foreach($item in @(@(202,'QA-72','38 mm'),@(312,'NF-85','46 mm'))){
            $y=$item[0]
            $g.DrawString('型号：',$font,[Drawing.Brushes]::Black,128,$y)
            $g.DrawString($item[1],$ascii,[Drawing.Brushes]::Black,258,$y+4)
            $g.DrawString('规格：',$font,[Drawing.Brushes]::Black,508,$y)
            $g.DrawString($item[2],$ascii,[Drawing.Brushes]::Black,650,$y+4)
        }
    }else{
        $g.DrawString('包装正面',$font,[Drawing.Brushes]::Black,128,80)
        $g.DrawString('包装规格：',$font,[Drawing.Brushes]::Black,128,202)
        $val=switch($variant){'unit-target'{'38 mm'} 'unit-other'{'46 mm'} default{'38mm'}}
        $g.DrawString($val,$ascii,[Drawing.Brushes]::Black,368,206)
    }
    $bmp.Save((Join-Path $Directory ($variant+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$font.Dispose()
$ascii.Dispose()

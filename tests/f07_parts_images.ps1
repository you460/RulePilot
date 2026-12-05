param([string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$num=[Drawing.Font]::new('Arial',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
function Sheet($name,$lines,$values){
    $bmp=[Drawing.Bitmap]::new(920,530)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::DimGray,58,38,790,443)
    $g.DrawString('包装正面',$font,[Drawing.Brushes]::Black,103,60)
    $y=155
    for($i=0;$i -lt $lines.Count;$i++){
        $g.DrawString($lines[$i],$font,[Drawing.Brushes]::Black,122,$y)
        if($values[$i]){$g.DrawString($values[$i],$num,[Drawing.Brushes]::Black,358,$y+5)}
        $y+=96
    }
    if($name -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Gray,350,340,136,65)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$parts=@('填充物甲：','填充物乙：','填充物丙：')
Sheet 'sum' $parts @('20%','30%','50%')
Sheet 'edge' $parts @('100%','0%','0%')
Sheet 'low' $parts @('20%','30%','49%')
Sheet 'decimal' $parts @('33.3%','33.3%','33.4%')
Sheet 'over' $parts @('101%','0%','0%')
Sheet 'minus' $parts @('-1%','51%','50%')
Sheet 'missing' @('填充物甲：','填充物乙：') @('50%','50%')
Sheet 'covered' $parts @('20%','30%','50%')
Sheet 'other-field' @('湿度：','填充物乙：','填充物丙：') @('20%','30%','50%')
Sheet 'date' @('生产日期：') @('2024-02-01')
Sheet 'claim' @('生产后30天内用于练习','生产日期：') @('','2024-02-01')
Sheet 'expiry' @('截止日期：') @('2024-02-01')
foreach($case in 'named-ok','named-total','named-range','named-unit','named-negative'){
    $bmp=[Drawing.Bitmap]::new(850,480)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::Gray,40,36,750,390)
    $g.DrawString('练习填充物比例',$font,[Drawing.Brushes]::Black,82,58)
    $names=@('棉粒','木粒','纸粒')
    $nums=switch($case){
        'named-ok'{@('25％','35％','40％')}
        'named-total'{@('25％','34％','40％')}
        'named-range'{@('125％','35％','40％')}
        'named-negative'{@('-12％','42％','70％')}
        'named-unit'{@('25g','35％','40％')}
    }
    for($i=0;$i -lt 3;$i++){$g.DrawString(($names[$i]+'： '+$nums[$i]),$font,[Drawing.Brushes]::Black,112,147+78*$i)}
    $bmp.Save((Join-Path $Directory ($case+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$font.Dispose()
$num.Dispose()

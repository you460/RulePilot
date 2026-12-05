param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{whole=@('仅供练习使用');wrap=@('仅供练','习使用');short=@('练习用');typo=@('仅供练习食用');both=@('仅供室内使用','适合室外长期放置');indoor=@('仅供室内使用');outdoor=@('适合室外长期放置');good=@('请勿倒置');bad=@('请倒置');suffix=@('倒置');mask=@('请勿倒置');manual=@('仅供练习使用');linked1=@('PACKAGE ID: ALPHA','仅供室内使用');linked2=@('PACKAGE ID: ALPHA','适合室外长期放置');other=@('PACKAGE ID: BRAVO','适合室外长期放置')}
$cases['flat-whole']=@('仅供练习使用')
$cases['flat-short']=@('练习用')
$cases['flat-pair']=@('仅供室内使用','适合室外长期放置')
$cases['flat-indoor']=@('仅供室内使用')
$cases['flat-good']=@('请勿倒置')
$cases['flat-bad']=@('请倒置')
$cases['flat-mask']=@('请勿倒置')
foreach($name in $cases.Keys){
    $bmp=[Drawing.Bitmap]::new(1150,740)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $caption=if($name -eq 'manual'){'使用说明'}else{'OUTER PACKAGE'}
    $g.DrawString($caption,$font,[Drawing.Brushes]::Black,65,37)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,65,132,1010,495)
    $g.FillRectangle([Drawing.Brushes]::White,148,203,793,258)
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $g.DrawRectangle($pen,148,203,793,258)
    if($name.StartsWith('flat-')){
        $g.Clear([Drawing.Color]::White)
        $g.DrawRectangle([Drawing.Pens]::Black,49,54,1017,551)
        $g.DrawString('包装正面',$font,[Drawing.Brushes]::Black,107,102)
    }
    $y=245
    foreach($s in $cases[$name]){$g.DrawString($s,$font,[Drawing.Brushes]::Black,205,$y);$y+=69}
    if($name -in 'mask','flat-mask'){$g.FillRectangle([Drawing.Brushes]::Silver,244,244,35,48)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose();$font.Dispose();$pen.Dispose();$bmp.Dispose()
}

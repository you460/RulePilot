param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$scenes=@(
    @('grams','背面','标称重量','625 g'),@('kilos','正面','标称重量','0.625 kg'),
    @('boundary','正面','标称重量','618.75 g'),@('over','正面','标称重量','618.74 g'),
    @('zero','正面','标称重量','0 g'),@('masked','背面','标称重量','625 g'),
    @('other','背面','总重','625 g'),@('unknown-unit','背面','标称重量','625 oz'),
    @('negative','正面','标称重量','-5 g')
)
foreach($s in $scenes){
    $bmp=[Drawing.Bitmap]::new(1150,740)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $en=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawString(('包装资料 / '+$s[1]),$font,[Drawing.Brushes]::Black,65,37)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,65,132,1010,495)
    $g.FillRectangle([Drawing.Brushes]::White,148,203,793,130)
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $g.DrawRectangle($pen,148,203,793,130)
    $g.DrawString(($s[2]+'：'),$font,[Drawing.Brushes]::Black,186,236)
    $valueX=if($s[2] -eq '总重'){282}else{346}
    $g.DrawString($s[3],$en,[Drawing.Brushes]::Black,$valueX,238)
    if($s[0] -eq 'masked'){$g.FillRectangle([Drawing.Brushes]::Silver,$valueX,235,125,43)}
    $bmp.Save((Join-Path $Directory ($s[0]+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $font.Dispose(); $en.Dispose(); $pen.Dispose(); $bmp.Dispose()
}

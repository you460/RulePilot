param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{
  warn=@('包装正面','充电前阅读说明')
  absent=@('包装正面','颜色：白色')
  mask=@('包装正面','充电前阅读说明')
  list=@('包装正面','内含物：灯座、支架')
  stacked=@('包装正面','内含物','灯座、挂钩、支架')
  pointer=@('包装正面','内含物','详见使用说明书')
  empty=@('包装正面','内含物：')
  old=@('包装正面','型号：OLD-258')
  new=@('包装正面','型号：NEW-258')
  lower=@('商品本体','型号：new-258')
  nodash=@('固定附签','主型号：NEW258')
  hidden=@('包装正面','型号：NEW-258')
}
foreach($name in $cases.Keys){
    $bmp=[Drawing.Bitmap]::new(1070,610)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawRectangle([Drawing.Pens]::Black,49,45,956,505)
    $g.DrawString($cases[$name][0],$font,[Drawing.Brushes]::Black,111,87)
    $g.DrawString($cases[$name][1],$font,[Drawing.Brushes]::Black,142,224)
    if($cases[$name].Count -gt 2){$g.DrawString($cases[$name][2],$font,[Drawing.Brushes]::Black,142,287)}
    if($name -eq 'mask'){$g.FillRectangle([Drawing.Brushes]::Silver,186,219,196,65)}
    if($name -eq 'hidden'){$g.FillRectangle([Drawing.Brushes]::Silver,239,221,123,62)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

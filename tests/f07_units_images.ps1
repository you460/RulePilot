param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{litre=@('容量: 0.75 L');millilitre=@('容量: 750 mL');cup=@('容量: 2 cups');volumeother=@('整箱容量: 750 mL');mask=@('容量: 750 mL');manual=@('容量: 750 mL');equal=@('净重: 750 g','总重: 0.75 kg');heavy=@('净重: 751 g','总重: 0.75 kg');light=@('净重: 250 g','总重: 1 kg');zero=@('净重: 0 g','总重: 1 kg');negative=@('净重: -2 g','总重: 1 kg');pound=@('净重: 1 lb','总重: 1 kg');net=@('净重: 750 g');gross=@('总重: 1 kg');height=@('可调高度: 100-250 mm');mixed=@('可调高度: 100 mm 至 25 cm');reversed=@('可调高度: 25-10 cm');feet=@('可调高度: 10-25 ft');length=@('包装长度: 100-250 mm')}
$cases['small-equal']=@('净重: 625 g','总重: 0.625 kg')
$cases['large-excess']=@('净重: 626 g','总重: 0.625 kg')
$cases['small-mixed']=@('可调高度: 95 mm 至 25 cm')
foreach($name in $cases.Keys){
    $bmp=[Drawing.Bitmap]::new(1000,610)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $size=if($name -like 'small-*'){28}elseif($name -like 'large-*'){43}else{36}
    $font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $caption=if($name -eq 'manual'){'使用说明'}else{'包装正面'}
    $g.DrawRectangle([Drawing.Pens]::Black,63,63,860,463)
    $g.DrawString($caption,$font,[Drawing.Brushes]::Black,115,99)
    $y=215
    foreach($s in $cases[$name]){$g.DrawString($s,$font,[Drawing.Brushes]::Black,115,$y);$y+=90}
    if($name -eq 'mask'){$g.FillRectangle([Drawing.Brushes]::Silver,223,213,89,53)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose();$font.Dispose();$bmp.Dispose()
}

param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{
    pkg=@('包装正面','主型号： AX-257','材料编号： QLAB-358267')
    cert=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 星河公司','状态： 有效')
    certB=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 青山公司','状态： 未作废')
    certSame=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 星河公司','状态： 未作废')
    certVoid=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 青山公司','状态： 已作废')
    certUnknown=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 青山公司','状态： 未作废')
    certOther=@('证明文件 / 首页','材料编号： QLAB-358269','联系方名称： 青山公司','状态： 有效')
    certBack=@('证明文件 / 续页','材料编号： QLAB-358267')
    certEmpty=@('证明文件 / 首页','材料编号：')
    annex=@('证明附图','型号： AX257','材料编号： QLAB-358267')
    annexModel=@('证明附图','型号： AX259','材料编号： QLAB-358267')
    annexNumber=@('证明附图','型号： AX257','材料编号： QLAB-358269')
    annexHalf=@('证明附图','型号： AX257')
    art=@('证明附图')
    hidden=@('证明附图','型号： AX257','材料编号： QLAB-358267')
}
$cases['pkgNested']=@('包装资料 / 正面','主型号： AX-257','材料编号： QLAB-358267')
$cases['certNested']=@('证明文件 / 首页','材料编号： QLAB-358267','联系方名称： 星河公司')
$cases['annexNumberOnly']=@('证明文件 / 附图','材料编号： QLAB-358267')
$cases['pkgShort']=@('包装实拍图','型号： AX257','材料编号： ZX-258')
$cases['certShort']=@('证明文件 / 首页','材料编号： ZX-258','联系方名称： 星河公司')
$cases['embeddedArt']=@('证明文件 / 首页','主型号： AX-257','材料编号： QLAB-358267')
foreach($name in $cases.Keys){
    $bmp=[Drawing.Bitmap]::new(1130,660)
    $g=[Drawing.Graphics]::FromImage($bmp);$g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawRectangle([Drawing.Pens]::Black,62,51,989,538)
    $g.DrawString($cases[$name][0],$font,[Drawing.Brushes]::Black,110,85)
    if($name -like '*Nested'){
        $g.Clear([Drawing.Color]::White)
        $g.DrawString($cases[$name][0],$font,[Drawing.Brushes]::Black,59,32)
        $g.FillRectangle([Drawing.Brushes]::Gainsboro,60,137,994,441)
        $g.FillRectangle([Drawing.Brushes]::White,118,184,859,332)
        $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
        $g.DrawRectangle($pen,118,184,859,332);$pen.Dispose()
    }
    for($i=1;$i -lt $cases[$name].Count;$i++){
        $g.DrawString($cases[$name][$i],$font,[Drawing.Brushes]::Black,153,(121+86*$i))
    }
    if($name -eq 'embeddedArt'){
        $g.DrawRectangle([Drawing.Pens]::Black,615,166,390,346)
        $g.DrawString('证明附图',$font,[Drawing.Brushes]::Black,651,195)
        $pen=[Drawing.Pen]::new([Drawing.Color]::Black,5)
        $g.DrawEllipse($pen,719,325,86,86);$pen.Dispose()
    }
    if($name -eq 'art'){
        $pen=[Drawing.Pen]::new([Drawing.Color]::Black,5)
        $g.DrawEllipse($pen,320,230,86,86);$pen.Dispose()
    }
    if($name -eq 'certUnknown'){$g.FillRectangle([Drawing.Brushes]::Silver,280,376,169,56)}
    if($name -eq 'hidden'){$g.FillRectangle([Drawing.Brushes]::Silver,338,291,160,55)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose();$font.Dispose();$bmp.Dispose()
}

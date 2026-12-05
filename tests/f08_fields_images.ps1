param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{id='材料编号： ABC';empty='材料编号：';footer='流水号： ABC';second='材料编号： ABC';unknown='材料编号： ABC';record='材料编号： QLAB-485202';manual='材料编号： ABC';listed='覆盖型号： AX-256';other='覆盖型号： AX-258';multi='覆盖型号： AX-256、BX-357';series='覆盖型号： AX系列';allmodels='覆盖型号： 全部型号';wild='覆盖型号： AX*';covered='覆盖型号： AX-256';version='版本： V2.5';decimal='版本： V2.50';hidden='版本： V2.5';wrong='设备版本： V2.5'}
$cases['printed']='材料编号： ZX872'
$cases['longmodel']='覆盖型号： MX-26-A'
$cases['smallversion']='版本： R3.7'
$cases['mixedlist']='覆盖型号： AX-256、全部型号'
foreach($name in $cases.Keys){
    $bmp=[Drawing.Bitmap]::new(1100,650)
    $g=[Drawing.Graphics]::FromImage($bmp);$g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $size=if($name -eq 'smallversion'){28}elseif($name -eq 'longmodel'){40}else{34}
    $font=[Drawing.Font]::new('Microsoft YaHei',$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $title=if($name -eq 'manual'){'包装正面'}elseif($name -eq 'second'){'证明文件 / 续页'}elseif($name -in 'unknown','printed'){'证明文件'}else{'证明文件 / 首页'}
    if($name -eq 'record'){
        $g.DrawString($title,$font,[Drawing.Brushes]::Black,57,34)
        $g.FillRectangle([Drawing.Brushes]::Gainsboro,56,135,970,432)
        $g.FillRectangle([Drawing.Brushes]::White,122,190,804,290)
        $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
        $g.DrawRectangle($pen,122,190,804,290);$pen.Dispose()
    }else{
        $g.DrawRectangle([Drawing.Pens]::Black,61,52,972,516)
        $g.DrawString($title,$font,[Drawing.Brushes]::Black,120,95)
    }
    if($name -eq 'printed'){$g.DrawString('第1页 / 共2页',$font,[Drawing.Brushes]::Black,174,411)}
    $yy=if($name -eq 'footer'){470}else{247}
    $g.DrawString($cases[$name],$font,[Drawing.Brushes]::Black,173,$yy)
    if($name -in 'hidden','covered'){$x=if($name -eq 'hidden'){285}else{359};$g.FillRectangle([Drawing.Brushes]::Silver,$x,245,112,54)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose();$font.Dispose();$bmp.Dispose()
}

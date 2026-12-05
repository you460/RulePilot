param([string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$num=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
foreach($scene in 'regular','void','expired-void','invalid','reversed','missing','mask','no-mark','unknown','negated','stamp','off-card','start-only','end-only','wrong-title'){
    $bitmap=[Drawing.Bitmap]::new(930,570)
    $g=[Drawing.Graphics]::FromImage($bitmap)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawRectangle([Drawing.Pens]::DimGray,63,53,768,450)
    $title=if($scene -eq 'wrong-title'){'产品说明'}else{'证明文件'}
    $g.DrawString($title,$font,[Drawing.Brushes]::Black,110,76)
    $start='2024-02-28'
    $end=switch($scene){'invalid'{'2024-02-30'} 'reversed'{'2024-02-25'} default{'2024-03-01'}}
    if($scene -ne 'end-only'){
        $g.DrawString('有效起始日：',$font,[Drawing.Brushes]::Black,132,176)
        $g.DrawString($start,$num,[Drawing.Brushes]::Black,351,179)
    }
    if($scene -notin 'missing','start-only'){
        $g.DrawString('有效截止日：',$font,[Drawing.Brushes]::Black,132,265)
        $g.DrawString($end,$num,[Drawing.Brushes]::Black,351,268)
    }
    $status=switch($scene){'void'{'记录状态：已作废'} 'expired-void'{'记录状态：已作废'} 'mask'{'记录状态：已作废'} 'unknown'{'记录状态：待核'} 'negated'{'记录状态：未作废'} 'stamp'{'作废'} 'no-mark'{''} default{'记录状态：有效'}}
    $g.DrawString($status,$font,[Drawing.Brushes]::Black,132,365)
    if($scene -eq 'mask'){$g.FillRectangle([Drawing.Brushes]::Silver,286,365,120,52)}
    if($scene -eq 'off-card'){$g.DrawString('作废',$font,[Drawing.Brushes]::Black,846,370)}
    $bitmap.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bitmap.Dispose()
}
$sm=[Drawing.Font]::new('Microsoft YaHei',29,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
foreach($variant in 'active-form','negated-form','blur-form','void-form','both-form','id-active','id-gap'){
    $bmp=[Drawing.Bitmap]::new(1080,660)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.FillRectangle([Drawing.Brushes]::WhiteSmoke,82,52,870,510)
    $g.DrawRectangle([Drawing.Pens]::Gray,82,52,870,510)
    $lines=@('证明文件','签发主体：青山工作室','产品名称：练习灯','文件版本：V2')
    $state=if($variant -eq 'negated-form'){'未作废'}elseif($variant -eq 'void-form'){'已作废'}else{'有效'}
    $lines+=('状态：'+$state)
    $y=82
    foreach($line in $lines){$g.DrawString($line,$sm,[Drawing.Brushes]::Black,146,$y);$y+=72}
    if($variant -in 'id-active','id-gap'){
        $g.DrawString('材料编号：',$sm,[Drawing.Brushes]::Black,146,463)
        $g.DrawString('QLAB-715239',$sm,[Drawing.Brushes]::Black,537,463)
        if($variant -eq 'id-gap'){$g.FillEllipse([Drawing.Brushes]::Silver,377,467,55,33)}
    }
    if($variant -eq 'blur-form'){$g.FillEllipse([Drawing.Brushes]::Silver,621,351,82,55)}
    if($variant -eq 'both-form'){$g.DrawString('作废',$sm,[Drawing.Brushes]::DarkRed,600,462)}
    $bmp.Save((Join-Path $Directory ($variant+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$sm.Dispose()
$font.Dispose()
$num.Dispose()

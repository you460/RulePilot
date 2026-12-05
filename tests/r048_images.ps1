param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'readable','masked-issue','masked-end','bad-date','reversed','distractor'){
    $bmp=[Drawing.Bitmap]::new(1320,850)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $en=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.DrawString('证明文件 / 正面',$font,[Drawing.Brushes]::Black,60,35)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,60,140,1190,610)
    $g.FillRectangle([Drawing.Brushes]::White,134,196,940,440)
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $g.DrawRectangle($pen,134,196,940,440)
    $end=if($scene -eq 'bad-date'){'2032-02-30'}elseif($scene -eq 'reversed'){'2032-02-15'}else{'2032-03-07'}
    $data=@(@('签发日','2031-12-15'),@('有效起始日','2032-02-28'),@('有效截止日',$end),@('打印日期','2022-06-15'))
    for($i=0;$i -lt 4;$i++){
        $title=$data[$i][0]
        if($scene -eq 'distractor' -and $i -eq 0){$title='登记日期'}
        $y=220+$i*92
        $g.DrawString(($title+'：'),$font,[Drawing.Brushes]::Black,170,$y)
        $x=188+($title.Length+1)*32
        $g.DrawString($data[$i][1],$en,[Drawing.Brushes]::Black,$x,($y+2))
        if(($scene -eq 'masked-issue' -and $i -eq 0) -or ($scene -eq 'masked-end' -and $i -eq 2)){
            $g.FillRectangle([Drawing.Brushes]::Silver,$x,$y,205,42)
        }
    }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $font.Dispose(); $en.Dispose(); $pen.Dispose(); $bmp.Dispose()
}

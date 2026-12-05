param([string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',36,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
function Sheet($name,$title,$rows){
    $bmp=[Drawing.Bitmap]::new(860,600)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    if($name -ne 'cropped'){foreach($i in 0,1){$g.DrawRectangle([Drawing.Pens]::Black,80+$i,60+$i,650-2*$i,475-2*$i)}}
    $g.DrawString($title,$font,[Drawing.Brushes]::Black,124,85)
    $y=185
    foreach($line in $rows){
       $g.DrawString($line,$font,[Drawing.Brushes]::Black,140,$y)
       $y+=92
    }
    if($name -in 'mask','stepmask'){$g.FillRectangle([Drawing.Brushes]::Gray,160,275,360,62)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$a='1 连接底座'
$b='2 固定主体'
$c='3 检查连接'
$u='使用时不可拆卸'
$s='收纳时可拆卸'
Sheet 'ordered' '组装说明' @($a,$b,$c)
Sheet 'missing' '组装说明' @($a,$c)
Sheet 'duplicate' '组装说明' @($a,$b,'2 检查连接')
Sheet 'reverse' '组装说明' @($b,$a,$c)
Sheet 'switch' '组装说明' @('1 固定主体','2 连接底座',$c)
Sheet 'stepmask' '组装说明' @($a,$b,$c)
Sheet 'cropped' '组装说明' @($a,$b,$c)
Sheet 'both' '使用说明' @($u,$s)
Sheet 'onlyuse' '使用说明' @($u)
Sheet 'onlystore' '使用说明' @($s)
Sheet 'swapped' '使用说明' @('使用时可拆卸','收纳时不可拆卸')
Sheet 'mask' '使用说明' @($u,$s)
$small=[Drawing.Font]::new('Microsoft YaHei',30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
foreach($variant in 'thin-positive','thin-duplicate','thin-store','thin-swapped','thin-missing','outside-title'){
    $bmp=[Drawing.Bitmap]::new(990,510)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $top=if($variant -eq 'outside-title'){100}else{35}
    $g.DrawRectangle([Drawing.Pens]::DimGray,64,$top,844,395)
    $caption=if($variant -eq 'outside-title'){'组装说明'}elseif($variant -like 'thin-s*'){'使用说明'}else{'包装正面'}
    $g.DrawString($caption,$small,[Drawing.Brushes]::Black,110,53)
    $body=switch($variant){
        'thin-duplicate'{@($a,$b,'2 检查连接')}
        'thin-store'{@($u,$s)}
        'thin-swapped'{@('使用时可拆卸','收纳时不可拆卸')}
        'thin-missing'{@($a,$b)}
        default{@($a,$b,$c)}
    }
    $y=146
    foreach($line in $body){$g.DrawString($line,$small,[Drawing.Brushes]::Black,175,$y);$y+=71}
    if($variant -eq 'thin-positive'){$g.DrawEllipse([Drawing.Pens]::Gray,766,70,32,32)}
    $bmp.Save((Join-Path $Directory ($variant+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
}
$small.Dispose()
$font.Dispose()

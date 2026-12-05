param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$cases=@{leap='20240229-007'; common='20230229-007'; century='19000229-321'; month='20241304-023'; joined='20240229007'; dot='20240229.007'; slash='20240229/007'; short='20240229-07'; long='20240229-0007'; mask='20240229-007'; adjacent='20240229-007'}
foreach ($scene in $cases.Keys) {
    $bmp=[Drawing.Bitmap]::new(1120,680)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::WhiteSmoke)
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('OUTER PACKAGE',$font,[Drawing.Brushes]::Black,100,85)
    $g.FillRectangle([Drawing.Brushes]::White,134,195,860,290)
    foreach($i in 0,1){$g.DrawRectangle([Drawing.Pens]::Black,(134+$i),(195+$i),(860-2*$i),(290-2*$i))}
    $title=if($scene -eq 'adjacent'){'产品编号：'}else{'批次号：'}
    $g.DrawString(($title+' '+$cases[$scene]),$font,[Drawing.Brushes]::Black,177,240)
    $g.DrawString('运输记录： 20240105-123',$font,[Drawing.Brushes]::Black,177,365)
    if($scene -eq 'mask'){ $g.FillRectangle([Drawing.Brushes]::Gray,307,240,290,49) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

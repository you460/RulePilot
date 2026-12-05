param([string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'front','back','front-empty','front-label','front-covered','body','paper','body-empty','fixed','unfixed','unknown','package-serial','front-and-back') {
    $bmp=[Drawing.Bitmap]::new(960,620)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    function frame($x,$y,$width,$height) {
        foreach($i in 0,1){$g.DrawRectangle([Drawing.Pens]::Black,($x+$i),($y+$i),($width-2*$i),($height-2*$i))}
    }
    function line($text,$y) {$g.DrawString($text,$font,[Drawing.Brushes]::Black,140,$y)}
    if ($scene -eq 'front-and-back') {
        frame 65 40 810 206
        line '包装正面' 90
        frame 65 278 810 270
        line '包装背面' 320
        line '型号： XR402' 420
    } else {
        frame 65 48 810 505
        $title=switch -wildcard ($scene) {
            'front*' {'包装正面'} 'back' {'包装背面'} 'body*' {'商品本体'}
            'fixed' {'商品本体'} 'unfixed' {'商品本体'} 'paper' {'可取下说明纸'} 'package-serial' {'包装背面'} 'unknown' {'运输记录'}
        }
        line $title 95
        if ($scene -in 'fixed','unfixed') {frame 105 214 650 280; line '固定铭牌' 245}
        if ($scene -eq 'fixed') {
            foreach($x in 123,720) {$g.FillEllipse([Drawing.Brushes]::Black,$x,230,13,13)}
        }
        if ($scene -in 'body','paper','fixed','unfixed','unknown','package-serial') {line '序列号：' 370}
        if ($scene -eq 'front-label') {
            frame 105 214 650 280
            line '型号标签' 245
            line '型号： XR402' 370
        }
        if ($scene -eq 'front') {line '型号：' 370}
        if ($scene -eq 'back') {line '型号： XR402' 370}
        if ($scene -in 'front','body','paper','fixed','unfixed','unknown','package-serial') {
            $g.FillRectangle([Drawing.Brushes]::Gray,380,367,220,54)
        }
        if ($scene -eq 'front-covered') {$g.FillRectangle([Drawing.Brushes]::Gray,132,367,420,64)}
    }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose(); $g.Dispose(); $bmp.Dispose()
}

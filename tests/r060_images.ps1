param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$scenes=@('pack','tag','disconnected','masked','package-batch','tag-batch','unknown')
$scenes+=1..6 | ForEach-Object { "pack-face-$_" }
$scenes+=1..2 | ForEach-Object { "tag-face-$_" }
foreach($scene in $scenes){
    $bmp=[Drawing.Bitmap]::new(1290,790)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.Brushes]::Black
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $caption=if($scene -eq 'unknown'){'资料'}else{'包装资料 / 正面'}
    $g.DrawString($caption,$font,$brush,45,35)
    if($scene -match '^(pack|tag)-face-([0-9]+)$'){
        $title=if($matches[1] -eq 'pack'){'外包装'}else{'附签'}
        $total=if($matches[1] -eq 'pack'){6}else{2}
        $g.DrawString(($title+'第'+$matches[2]+'面/共'+$total+'面'),$font,$brush,652,35)
    }
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,45,140,1180,570)
    $isTag=$scene -like 'tag*' -or $scene -eq 'disconnected'
    if($isTag){
        $g.DrawRectangle($pen,104,192,367,440)
        $g.DrawString('OUTER PACKAGE',$font,$brush,138,222)
        $x=610
        if($scene -ne 'disconnected'){
            $link=[Drawing.Pen]::new([Drawing.Color]::Black,5)
            $g.DrawLine($link,468,311,613,336)
            $link.Dispose()
        }
    }else{$x=175}
    $g.FillRectangle([Drawing.Brushes]::White,$x,276,550,156)
    $g.DrawRectangle($pen,$x,276,550,156)
    $text=if($scene -like '*batch' -or $scene -like '*-face-*'){'批次： X78'}else{'型号： AB708'}
    $g.DrawString($text,$font,$brush,($x+31),308)
    if($scene -eq 'masked'){ $g.FillRectangle([Drawing.Brushes]::Gray,($x+125),310,160,44) }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose();$pen.Dispose();$g.Dispose();$bmp.Dispose()
}

param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($name in @('whole','crop','top-cut','edge-mask','text-mask','side','unidentified','linked','linked-product','separate','masked-link','tag-alone','object-alone','tag-close','connector-alone')){
    $bmp=[Drawing.Bitmap]::new(1040,620)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $pen=[Drawing.Pen]::new([Drawing.Color]::Black,4)
    $black=[Drawing.Brushes]::Black
    if($name -in @('whole','crop','top-cut','edge-mask','text-mask','side','unidentified')){
        $x=if($name -eq 'crop'){-80}else{64}
        $y=if($name -eq 'top-cut'){-80}else{44}
        $g.FillRectangle([Drawing.Brushes]::Gainsboro,$x,$y,864,478)
        $g.DrawRectangle($pen,$x,$y,864,478)
        $title=if($name -eq 'side'){'包装资料 / 背面'}elseif($name -eq 'unidentified'){'资料记录'}else{'包装资料 / 正面'}
        $g.DrawString($title,$font,$black,172,116)
        $g.DrawString('型号 3216',$font,$black,172,280)
        if($name -eq 'text-mask'){$g.FillRectangle([Drawing.Brushes]::Gray,161,259,255,72)}
        if($name -eq 'edge-mask'){$g.FillRectangle([Drawing.Brushes]::Gray,36,248,70,104)}
    }elseif($name -eq 'connector-alone'){
        $g.DrawRectangle($pen,220,124,550,265)
        $g.DrawString('CONNECTOR',$font,$black,255,160)
        $g.DrawLine($pen,330,290,596,290)
    }else{
        if($name -notin @('tag-alone','tag-close')){
            $g.DrawRectangle($pen,66,102,366,368)
            $caption=if($name -eq 'linked-product'){'PRODUCT'}else{'OUTER PACKAGE'}
            $g.DrawString($caption,$font,$black,100,153)
        }
        if($name -ne 'object-alone'){
            $right=if($name -eq 'tag-close'){530}else{320}
            $g.DrawRectangle($pen,648,158,$right,230)
            $g.DrawString('HANG TAG',$font,$black,672,192)
            $g.DrawString('型号 3216',$font,$black,672,290)
        }
        if($name -in @('linked','linked-product','masked-link')){
            $g.DrawLine($pen,431,282,649,282)
            if($name -eq 'masked-link'){$g.FillRectangle([Drawing.Brushes]::Gray,518,251,53,62)}
        }
    }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $pen.Dispose()
    $font.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

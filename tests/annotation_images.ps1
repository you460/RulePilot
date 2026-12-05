param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Microsoft YaHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$latin=[Drawing.Font]::new('Arial',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$keyFont=[Drawing.Font]::new('SimHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$ink=[Drawing.Brushes]::Black
$results=@{}
function Find-Ink($bmp,$left,$top,$right,$bottom) {
    $a=$right; $b=$bottom; $c=$left; $d=$top
    for ($y=$top; $y -lt $bottom; $y++) {
        for ($x=$left; $x -lt $right; $x++) {
            if ($bmp.GetPixel($x,$y).R -lt 170) {
                $a=[Math]::Min($a,$x); $b=[Math]::Min($b,$y)
                $c=[Math]::Max($c,$x+1); $d=[Math]::Max($d,$y+1)
            }
        }
    }
    @($a,$b,$c,$d)
}
function Draw-Record($name,$x,$y,$mask,$number,$headingFont) {
    $bmp=[Drawing.Bitmap]::new(1120,720)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString('包装资料',$font,$ink,$x,30)
    $g.DrawRectangle([Drawing.Pens]::Black,$x-18,$y-12,760,250)
    $g.DrawRectangle([Drawing.Pens]::Black,$x-17,$y-11,758,248)
    $g.DrawString('型号：',$headingFont,$ink,$x,$y)
    # Use conventional full-width key punctuation. The Latin value contains a
    # genuine internal space and mixed case, drawn as one run.
    $g.DrawString('Lamp 82',$latin,$ink,($x+96),($y+2))
    if ($mask) {
        $g.FillRectangle([Drawing.Brushes]::Gray,($x+96),$y,136,43)
    }
    $g.DrawString('材料编号：',$font,$ink,$x,($y+72))
    $g.DrawString($number,$latin,$ink,($x+160),($y+74))
    $g.DrawString('记录状态：有效',$font,$ink,$x,($y+144))
    $modelBox=Find-Ink $bmp $x $y ($x+420) ($y+60)
    if($mask){ $modelBox=@(($x+96),$y,($x+232),($y+43)) }
    $results[$name]=@{model=$modelBox;material_number=(Find-Ink $bmp $x ($y+65) ($x+620) ($y+132))}
    $bmp.Save((Join-Path $Directory "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}
Draw-Record 'first' 81 145 $false 'QLAB-28416' $font
Draw-Record 'second' 185 263 $true 'QLAB-617825' $keyFont
Draw-Record 'unlocated' 185 263 $true 'QLAB-617825' $font
$results | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8NoBOM (Join-Path $Directory 'known-boxes.json')
$font.Dispose(); $latin.Dispose(); $keyFont.Dispose()

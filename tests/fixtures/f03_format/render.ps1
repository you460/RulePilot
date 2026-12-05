# Recipes arrive on stdin. Only printable page fields reach the renderer.
param([Parameter(Mandatory)][string]$Directory)
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Drawing
$qr = @(
'1111111011110100001111111'
'1000001000011110101000001'
'1011101001010101001011101'
'1011101000110101101011101'
'1011101000111110101011101'
'1000001001010010001000001'
'1111111010101010101111111'
'0000000011001110000000000'
'1101101001001011101000001'
'1001100110100011000111110'
'0111011011001001001011001'
'0100000000000010101101111'
'1011111111100010001100001'
'1111110010101011110010010'
'1101001110000011001011111'
'1000100101101000010101101'
'1010011100111101111110110'
'0000000011110000100010110'
'1111111001101110101010001'
'1000001001010101100010000'
'1011101010110101111110011'
'1011101010001110011000011'
'1011101000010100110011111'
'1000001011111100010110111'
'1111111010111101100001001'
)
$font = [Drawing.Font]::new('Microsoft YaHei',30,0,[Drawing.GraphicsUnit]::Pixel)
$heading = [Drawing.Font]::new('Microsoft YaHei',25,1,[Drawing.GraphicsUnit]::Pixel)
$hatch = [Drawing.Drawing2D.HatchBrush]::new('ForwardDiagonal',[Drawing.Color]::DarkSlateGray,[Drawing.Color]::Silver)
try {
    foreach ($page in ([Console]::In.ReadToEnd() | ConvertFrom-Json)) {
        $b = [Drawing.Bitmap]::new([int]$page.width,[int]$page.height)
        $g = [Drawing.Graphics]::FromImage($b)
        try {
            $g.TextRenderingHint = 'AntiAliasGridFit'
            $g.Clear([Drawing.Color]::WhiteSmoke)
            $g.FillRectangle([Drawing.Brushes]::Wheat,32,26,956,428)
            $g.DrawRectangle([Drawing.Pens]::SaddleBrown,32,26,956,428)
            $g.DrawString('禾屿文具  /  包装正面',$heading,[Drawing.Brushes]::Black,68,46)
            $g.DrawRectangle([Drawing.Pens]::Black,62,102,898,320)
            $g.FillRectangle([Drawing.Brushes]::White,63,103,896,318)
            $g.DrawString($page.heading,$heading,[Drawing.Brushes]::Black,88,117)
            foreach ($row in $page.rows) {
                $y = [int]$row.y
                if ($null -ne $row.name) {
                    $g.DrawString($row.name,$font,[Drawing.Brushes]::Black,96,$y)
                }
                if ($row.text) {
                    $g.DrawString($row.text,$font,[Drawing.Brushes]::Black,352,$y)
                }
                if ($row.cover) {
                    $g.FillRectangle($hatch,346,$y,426,50)
                    $g.DrawRectangle([Drawing.Pens]::DimGray,346,$y,426,50)
                }
            }
            if ($page.qr) {
                # 25 modules, 5 pixels per module, with a four-module quiet zone.
                $g.FillRectangle([Drawing.Brushes]::White,768,237,165,165)
                for ($y=0;$y -lt 25;$y++) {
                    for ($x=0;$x -lt 25;$x++) {
                        if ($qr[$y][$x] -eq '1') {
                            $g.FillRectangle([Drawing.Brushes]::Black,(788+5*$x),(257+5*$y),5,5)
                        }
                    }
                }
            }
            $path = Join-Path $Directory $page.file
            $b.Save($path,[Drawing.Imaging.ImageFormat]::Png)
        } finally { $g.Dispose(); $b.Dispose() }
        $decoded = [Drawing.Bitmap]::new($path)
        try {
            if ($decoded.Width -ne $page.width -or $decoded.Height -ne $page.height -or
                $decoded.RawFormat.Guid -ne [Drawing.Imaging.ImageFormat]::Png.Guid) { throw "Invalid PNG: $path" }
            $null = $decoded.GetPixel(($decoded.Width-1),($decoded.Height-1))
        } finally { $decoded.Dispose() }
    }
} finally { $font.Dispose(); $heading.Dispose(); $hatch.Dispose() }

param([Parameter(Mandatory=$true)][string]$Directory)
# Deterministic, human-readable image fixtures. Run using PowerShell 7 (UTF-8).
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$font = [Drawing.Font]::new('Microsoft YaHei', 32, [Drawing.FontStyle]::Regular, [Drawing.GraphicsUnit]::Pixel)
$pen = [Drawing.Pen]::new([Drawing.Color]::DarkSlateGray, 3)
function Write-Page($Name, $Title, $Fields, $Offset) {
    $canvas = [Drawing.Bitmap]::new(1120, 740)
    $g = [Drawing.Graphics]::FromImage($canvas)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.DrawString($Title, $font, [Drawing.Brushes]::Black, 63, 45)
    $g.DrawRectangle($pen, $Offset, 140, 840, $Fields.Count * 66 + 34)
    $y = 158
    foreach ($line in $Fields) {
        $g.DrawString($line, $font, [Drawing.Brushes]::Black, $Offset+22, $y)
        $y += 66
    }
    $canvas.Save((Join-Path $Directory $Name), [Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $canvas.Dispose()
}
function Write-Proof($Name, $Number, $State) {
    Write-Page $Name '证明文件' @("材料编号： $Number", '覆盖型号： XR482', '有效起始日： 2026-01-01',
        '有效截止日： 2029-12-31', "记录状态： $State") 125
}
Write-Page 'package.png' '包装标签' @('LABEL AFFIXED TO OUTER PACKAGE', '型号： XR482', '材料编号： QLAB-582346', '记录状态： 有效') 85
Write-Proof 'different.png' 'QLAB-582349' '有效'
Write-Proof 'same.png' 'QLAB-582346' '有效'
Write-Proof 'old.png' 'QLAB-582349' '已作废'
Write-Proof 'uncertain.png' 'QLAB-582349' '待核'
Write-Proof 'dot.png' 'QLAB.582346' '有效'
Write-Proof 'space.png' 'QLAB-582 346' '有效'
$font.Dispose()
$pen.Dispose()

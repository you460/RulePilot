param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($name in @('1','2','3','4','0','covered','solo','conflict','foreign')){
    $bmp=[Drawing.Bitmap]::new(960,540)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',36,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.Brushes]::Black
    $g.DrawString('证明文件',$font,$brush,64,48)
    $identifier=if($name -eq 'foreign'){'B'}else{'A'}
    $g.DrawString(('档案 '+$identifier),$font,$brush,64,160)
    $num=if($name -in @('solo','conflict')){'1'}elseif($name -in @('covered','foreign')){'2'}else{$name}
    $page=if($name -eq 'solo'){'第 1 页'}elseif($name -eq 'conflict'){'第 1 页 / 共 2 页'}else{'第 '+$num+' 页 / 共 3 页'}
    $g.DrawString($page,$font,$brush,120,380)
    if($name -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Gray,169,378,36,55)}
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

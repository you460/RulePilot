param([string]$Directory)
$ErrorActionPreference="Stop"
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new("Microsoft YaHei",30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$brush=[Drawing.Brushes]::Black
$line=[Drawing.Pen]::new([Drawing.Color]::Black,4)
foreach($kind in 'printed','attached','cut','hidden','empty','packonly','tagonly','tagblank','ring','disk','blank','covered','back'){
    $b=[Drawing.Bitmap]::new(1080,540)
    $g=[Drawing.Graphics]::FromImage($b)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $both=$kind -in 'attached','cut','hidden','empty','tagblank'
    $w=if($both){430}else{880}
    $g.DrawRectangle([Drawing.Pens]::Black,48,55,$w,420)
    $title=switch($kind){'back'{'包装背面'} 'tagonly'{'附签全貌'} default{'包装正面'}}
    $g.DrawString($title,$font,$brush,88,90)
    if($kind -in 'printed','tagonly'){$g.DrawString('材料编号：7286',$font,$brush,87,193)}
    if($kind -in 'packonly','empty','attached','tagblank','hidden','cut'){$g.DrawString('型号：1234',$font,$brush,86,182)}
    if($both){
        $g.DrawRectangle([Drawing.Pens]::Black,681,124,340,275)
        $g.DrawString('附签全貌',$font,$brush,709,153)
        $text=if($kind -in 'empty','tagblank'){'型号：2346'}else{'材料编号：7286'}
        $g.DrawString($text,$font,$brush,709,245)
        if($kind -eq 'cut'){
            $g.DrawLine($line,478,321,549,321)
            $g.DrawLine($line,609,321,681,321)
            $g.FillEllipse($brush,539,315,12,12)
            $g.FillEllipse($brush,607,315,12,12)
        }else{
            $g.DrawLine($line,478,321,681,321)
            if($kind -eq 'hidden'){$g.FillRectangle([Drawing.Brushes]::Silver,550,301,70,42)}
        }
    }
    if($kind -in 'ring','back'){$g.DrawEllipse($line,353,208,78,78)}
    if($kind -eq 'disk'){$g.FillEllipse($brush,353,208,78,78)}
    if($kind -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Silver,340,205,105,94)}
    $b.Save((Join-Path $Directory ($kind+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $b.Dispose()
}
$line.Dispose()
$font.Dispose()

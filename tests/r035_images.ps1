param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'zh','en','both','missing-en','case','letter','masked','noise','unknown-mode','invalid-mode','spacing','split'){
    $bmp=[Drawing.Bitmap]::new(1150,740)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $en=[Drawing.Font]::new('Arial',34,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $caption=if($scene -eq 'en'){'使用说明'}else{'包装资料 / 正面'}
    $g.DrawString($caption,$font,[Drawing.Brushes]::Black,65,37)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,65,132,1010,495)
    $g.FillRectangle([Drawing.Brushes]::White,148,203,793,258)
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    $g.DrawRectangle($pen,148,203,793,258)
    if($scene -in 'zh','both','missing-en','unknown-mode','invalid-mode'){$g.DrawString('保持干燥',$font,[Drawing.Brushes]::Black,187,229)}
    $english=switch($scene){
        'en'{'Keep dry'} 'both'{'Keep dry'} 'case'{'keep dry'} 'letter'{'Keep day'}
        'masked'{'Keep dry'} 'noise'{'STORE COOL'} 'spacing'{'Keep  dry'} 'split'{'Keep'}
    }
    if($english){$g.DrawString($english,$en,[Drawing.Brushes]::Black,187,330)}
    if($scene -eq 'split'){$g.DrawString('dry',$en,[Drawing.Brushes]::Black,480,235)}
    if($scene -eq 'noise'){$g.DrawString('档案 / Keep dry',$en,[Drawing.Brushes]::Black,655,39)}
    if($scene -eq 'masked'){$g.FillRectangle([Drawing.Brushes]::Silver,266,327,120,48)}
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $font.Dispose(); $en.Dispose(); $pen.Dispose(); $bmp.Dispose()
}

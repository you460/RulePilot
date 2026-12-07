# Render an independent alphabet; no task values or material bytes enter here.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$result=[Collections.Generic.List[object]]::new()
foreach($family in 'Arial','Microsoft YaHei','Segoe UI','Consolas'){
    $b=[Drawing.Bitmap]::new(60,60)
    $g=[Drawing.Graphics]::FromImage($b)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new($family,28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    foreach($ch in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-'.ToCharArray()){
        $g.Clear([Drawing.Color]::White)
        $g.DrawString([string]$ch,$font,[Drawing.Brushes]::Black,3,2)
        $lines=foreach($y in 0..46){
            $chars=foreach($x in 0..42){if($b.GetPixel($x,$y).R -lt 140){'#'}else{'.'}}
            -join $chars
        }
        $result.Add(@{font=$family;symbol=[string]$ch;rows=$lines})
    }
    $font.Dispose();$g.Dispose();$b.Dispose()
}
[Console]::WriteLine((ConvertTo-Json -InputObject $result -Depth 4 -Compress))

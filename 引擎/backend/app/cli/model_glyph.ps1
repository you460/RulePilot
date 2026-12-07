param([string]$Word,[int]$Index,[int]$MinSize,[int]$MaxSize)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$families=@('Arial','Microsoft YaHei','Segoe UI','Consolas','Times New Roman','Calibri','Cambria')
$width=620
$height=70
$forms=@('I','l','1')
$count=$families.Count*($MaxSize-$MinSize+1)*$forms.Count
# Stream one grayscale plane per rendered line. No image or page metadata is passed here.
$stream=[IO.Compression.GZipStream]::new([Console]::OpenStandardOutput(),[IO.Compression.CompressionLevel]::Fastest)
foreach($family in $families){
    for($size=$MinSize;$size -le $MaxSize;$size++){
        $font=[Drawing.Font]::new($family,$size,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
        foreach($form in $forms){
            $bmp=[Drawing.Bitmap]::new($width,$height,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
            $g=[Drawing.Graphics]::FromImage($bmp)
            $g.Clear([Drawing.Color]::White)
            $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
            $g.DrawString($Word.Remove($Index,1).Insert($Index,$form),$font,[Drawing.Brushes]::Black,2,2)
            $rect=[Drawing.Rectangle]::new(0,0,$width,$height)
            $bits=$bmp.LockBits($rect,[Drawing.Imaging.ImageLockMode]::ReadOnly,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
            $bytes=[byte[]]::new($bits.Stride*$height)
            [Runtime.InteropServices.Marshal]::Copy($bits.Scan0,$bytes,0,$bytes.Length)
            $bmp.UnlockBits($bits)
            $stream.Write($bytes,0,$bytes.Length)
            $g.Dispose();$bmp.Dispose()
        }
        $font.Dispose()
    }
}
$stream.Dispose()

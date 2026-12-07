# Supply white OCR margin without admitting pixels outside the cited rectangle.
param([int]$Left,[int]$Top,[int]$Width,[int]$Height,[int]$Margin)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$stream = [IO.MemoryStream]::new()
[Console]::OpenStandardInput().CopyTo($stream)
$stream.Position = 0
$image = [Drawing.Bitmap]::new($stream)
$rect = [Drawing.Rectangle]::new($Left,$Top,$Width,$Height)
$crop = $image.Clone($rect,$image.PixelFormat)
$padded = [Drawing.Bitmap]::new($Width+2*$Margin,$Height+2*$Margin)
$g = [Drawing.Graphics]::FromImage($padded)
try {
    $g.Clear([Drawing.Color]::White)
    $g.DrawImageUnscaled($crop,$Margin,$Margin)
    $out = [IO.MemoryStream]::new()
    $padded.Save($out,[Drawing.Imaging.ImageFormat]::Png)
    $out.Position = 0
    $out.CopyTo([Console]::OpenStandardOutput())
    $out.Dispose()
} finally {
    $g.Dispose(); $padded.Dispose(); $crop.Dispose(); $image.Dispose(); $stream.Dispose()
}

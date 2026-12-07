# Windows PowerShell 5.1, Windows.Media.Ocr. Input is image bytes on stdin.
param([int]$Left, [int]$Top, [int]$Width, [int]$Height, [ValidateSet(1,2)][int]$Scale=2)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-Result($operation, $resultType) {
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}
$memory = New-Object System.IO.MemoryStream
[Console]::OpenStandardInput().CopyTo($memory)
$memory.Position = 0
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
$decoder = Await-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])

if ([long]$decoder.PixelWidth * $decoder.PixelHeight -gt 8000000) { throw 'image_pixel_limit' }
$bitmapType = [Windows.Graphics.Imaging.SoftwareBitmap]
if ($Width -gt 0) {
    $bounds = [Windows.Graphics.Imaging.BitmapBounds,Windows.Graphics.Imaging,ContentType=WindowsRuntime]::new()
    $bounds.X = $Left; $bounds.Y = $Top; $bounds.Width = $Width; $bounds.Height = $Height
    $transform = [Windows.Graphics.Imaging.BitmapTransform,Windows.Graphics.Imaging,ContentType=WindowsRuntime]::new()
    # BitmapTransform applies scaling before cropping. Scale the coordinates too.
    $transform.ScaledWidth = $Scale * $decoder.PixelWidth
    $transform.ScaledHeight = $Scale * $decoder.PixelHeight
    $bounds.X *= $Scale; $bounds.Y *= $Scale; $bounds.Width *= $Scale; $bounds.Height *= $Scale
    $transform.Bounds = $bounds
    $op = $decoder.GetSoftwareBitmapAsync($decoder.BitmapPixelFormat, $decoder.BitmapAlphaMode, $transform, 0, 0)
    $bitmap = Await-Result $op $bitmapType
} else {
    $bitmap = Await-Result ($decoder.GetSoftwareBitmapAsync()) $bitmapType
}

$language = [Windows.Globalization.Language]::new('zh-Hans-CN')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
if (!$engine) { throw 'ocr_language_unavailable' }
$result = Await-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$lines = @(foreach ($line in $result.Lines) {
    $words = @(foreach ($word in $line.Words) {
        $r = $word.BoundingRect
        @{text=$word.Text; rect=@($r.X,$r.Y,$r.Width,$r.Height)}
    })
    @{text=$line.Text; words=$words}
})
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$output = @{language=$engine.RecognizerLanguage.LanguageTag; width=$bitmap.PixelWidth; height=$bitmap.PixelHeight; lines=$lines}
if (!$Width) {
    # Transfer a lossless raster for checking borders and printed separator shapes.
    Add-Type -AssemblyName System.Drawing
    $str = [IO.MemoryStream]::new($memory.ToArray())
    $src = [Drawing.Bitmap]::new($str)
    $rgb = [Drawing.Bitmap]::new($src.Width, $src.Height, [Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $graphics = [Drawing.Graphics]::FromImage($rgb)
    $graphics.Clear([Drawing.Color]::White)
    $graphics.DrawImageUnscaled($src, 0, 0)
    $packed = [IO.MemoryStream]::new()
    $gzip = [IO.Compression.GZipStream]::new($packed, [IO.Compression.CompressionMode]::Compress, $true)
    $raw = [IO.MemoryStream]::new()
    $rgb.Save($raw, [Drawing.Imaging.ImageFormat]::Bmp)
    $raw.Position = 0
    $raw.CopyTo($gzip)
    $gzip.Dispose()
    $output.raster = [Convert]::ToBase64String($packed.ToArray())
    $graphics.Dispose(); $rgb.Dispose(); $src.Dispose(); $str.Dispose(); $raw.Dispose(); $packed.Dispose()
}
[Console]::WriteLine(($output | ConvertTo-Json -Depth 7 -Compress))

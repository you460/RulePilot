param([int]$X,[int]$Y,[int]$W,[int]$H,[string]$Ocr,[string]$Declared)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
function Grid([Drawing.Bitmap]$bmp,[Drawing.Rectangle]$region) {
  $xl=$region.Right;$yt=$region.Bottom;$xr=0;$yb=0
  for($i=$region.Left;$i -lt $region.Right;$i++){
    for($j=$region.Top;$j -lt $region.Bottom;$j++){
      if($bmp.GetPixel($i,$j).GetBrightness() -lt .66){
        $xl=[Math]::Min($xl,$i);$xr=[Math]::Max($xr,$i);$yt=[Math]::Min($yt,$j);$yb=[Math]::Max($yb,$j)
      }
    }
  }
  if($xl -gt $xr){throw 'no_ink'}
  $rect=[Drawing.Rectangle]::new($xl,$yt,$xr-$xl+1,$yb-$yt+1)
  $data=New-Object byte[] (160*32)
  for($j=0;$j -lt 32;$j++){for($i=0;$i -lt 160;$i++){
    $sx=$rect.X+[int][Math]::Floor(($i+.5)*$rect.Width/160)
    $sy=$rect.Y+[int][Math]::Floor(($j+.5)*$rect.Height/32)
    if($bmp.GetPixel($sx,$sy).GetBrightness() -lt .66){$data[$j*160+$i]=1}
  }}
  return ,$data
}
function Measure-TextPixels($base,$word,$font) {
  $canvas=[Drawing.Bitmap]::new(720,80)
  $g=[Drawing.Graphics]::FromImage($canvas);$g.Clear([Drawing.Color]::White)
  $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $g.DrawString($word,$font,[Drawing.Brushes]::Black,3,3)
  $width=[Math]::Min(720,[int]$g.MeasureString($word,$font).Width+16)
  $test=Grid $canvas ([Drawing.Rectangle]::new(0,0,$width,72))
  $overlap=0;$union=0
  for($i=0;$i -lt $base.Length;$i++){
    if($base[$i] -or $test[$i]){$union++}
    if($base[$i] -and $test[$i]){$overlap++}
  }
  $g.Dispose();$canvas.Dispose()
  return $overlap/$union
}
$stream=[System.IO.MemoryStream]::new()
[Console]::OpenStandardInput().CopyTo($stream)
$stream.Position=0
$img=[Drawing.Bitmap]::new($stream)
$base=Grid $img ([Drawing.Rectangle]::new($X,$Y,$W,$H))
$img.Dispose()
$stream.Dispose()
$scores=@()
foreach($family in @('Microsoft YaHei','Segoe UI','Arial','Tahoma','Georgia','Consolas','Times New Roman')){
  $font=[Drawing.Font]::new($family,32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
  $scores+=@{font=$family;ocr=(Measure-TextPixels $base $Ocr $font);declared=(Measure-TextPixels $base $Declared $font)}
  $font.Dispose()
}
ConvertTo-Json -InputObject $scores -Depth 5 -Compress


param([Parameter(Mandatory)][string]$Batch)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$rows=Get-Content (Join-Path $Batch 'test-only/expectations.jsonl') -Encoding utf8 | ConvertFrom-Json
function Open-Page($row) {
    $path=Join-Path (Join-Path $Batch 'inputs') $row.path
    return [Drawing.Bitmap]::new($path)
}
function Digest-Masked($img,$box) {
    $gfx=[Drawing.Graphics]::FromImage($img)
    try {
        $gfx.FillRectangle([Drawing.Brushes]::White,[int]$box[0],[int]$box[1],
                           [int]($box[2]-$box[0]),[int]($box[3]-$box[1]))
    } finally {$gfx.Dispose()}
    $stream=[IO.MemoryStream]::new()
    try {
        $img.Save($stream,[Drawing.Imaging.ImageFormat]::Png)
        return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream.ToArray()))
    } finally {$stream.Dispose()}
}
foreach ($row in $rows) {
    $img=Open-Page $row
    try {
        if ($img.RawFormat.Guid -ne [Drawing.Imaging.ImageFormat]::Png.Guid -or
            $img.Width -ne $row.size[0] -or $img.Height -ne $row.size[1]) {throw "Invalid image $($row.path)"}
        foreach ($f in $row.fields) {
            $box=$f.value_region
            $hasInk=$false
            for ($y=$box[1];$y -lt $box[3] -and !$hasInk;$y+=2) {
                for ($x=$box[0];$x -lt $box[2];$x+=2) {
                    if ($img.GetPixel($x,$y).R -lt 180) {$hasInk=$true;break}
                }
            }
            if ($hasInk -ne ($f.state -in 'visible','occluded')) {throw "Unexpected ink $($row.path) $($f.field)"}
        }
    } finally {$img.Dispose()}
}
foreach ($group in ($rows | Group-Object rule_id)) {
    $a,$b=$group.Group | Where-Object controlled_pair_position | Sort-Object controlled_pair_position
    $changed=@(for ($i=0;$i -lt $a.fields.Count;$i++) {
        if ($a.fields[$i].visible_value -cne $b.fields[$i].visible_value) {$i}
    })
    if ($changed.Count -ne 1 -or $a.sha256 -eq $b.sha256) {throw "Invalid controlled pair"}
    $one=Open-Page $a
    $two=Open-Page $b
    try {
        $box=$a.fields[$changed[0]].value_region
        if ((Digest-Masked $one $box) -ne (Digest-Masked $two $box)) {throw "Pixels differ outside $($group.Name) field"}
    } finally {$one.Dispose();$two.Dispose()}
}

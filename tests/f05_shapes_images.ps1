param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$font=[Drawing.Font]::new('Arial',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$pen=[Drawing.Pen]::new([Drawing.Color]::Black,4)
$ink=[Drawing.Brushes]::Black
$scenes='ring','disk','arc','letter','patch-ring','patch-inside','pair','reverse','aligned','single','pair-back','three','two','four','three-void','four-void','three-outline','covered','crop'
foreach($s in $scenes) {
    $bmp=[Drawing.Bitmap]::new(800,480)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::SingleBitPerPixelGridFit
    $g.DrawRectangle($pen,38,36,724,407)
    $title=if($s -eq 'pair-back') {'PACKAGE BACK'} else {'PACKAGE FRONT'}
    $g.DrawString($title,$font,$ink,85,78)
    function Star($cx,$cy,$radius,$outline) {
        $points=for($k=0;$k -lt 10;$k++){
            $r=if($k%2){$radius*.43}else{$radius}
            $a=-[Math]::PI/2+$k*[Math]::PI/5
            [Drawing.Point]::new([int][Math]::Round($cx+$r*[Math]::Cos($a)),[int][Math]::Round($cy+$r*[Math]::Sin($a)))
        }
        if($outline){$g.DrawPolygon($pen,[Drawing.Point[]]$points)}else{$g.FillPolygon($ink,[Drawing.Point[]]$points)}
    }
    switch ($s) {
        {$_ -in 'ring','letter','patch-ring','patch-inside'} {$g.DrawEllipse($pen,250,180,100,100)}
        'disk' {$g.FillEllipse($ink,250,180,100,100)}
        'arc' {$g.DrawArc($pen,250,180,100,100,70,310)}
        'letter' {$g.DrawString('ABC',$font,$ink,269,210)}
        'patch-inside' {$g.FillRectangle([Drawing.Brushes]::Gray,275,207,55,43)}
        'patch-ring' {$g.FillRectangle([Drawing.Brushes]::Gray,293,165,100,65)}
        {$_ -in 'pair','pair-back','reverse','aligned','single'} {
            $x=if($s -eq 'reverse'){490}else{190}
            $g.FillEllipse($ink,$x,166,80,80)
            $sx=if($s -in 'reverse','aligned'){190}else{490}
            if($s -ne 'single'){$g.FillRectangle($ink,$sx,298,80,80)}
        }
        {$_ -in 'three','two','four','three-void','four-void','three-outline','covered','crop'} {
            $n=if($s -eq 'two'){2}elseif($s -in 'four','four-void','three-outline'){4}else{3}
            for($i=0;$i -lt $n;$i++) {Star (140+$i*156) 240 41 ($s -eq 'three-outline' -and $i -eq 3)}
            if($s -in 'three-void','four-void') {
                $cx=140+($n-1)*156
                $g.DrawRectangle($pen,($cx-66),172,132,169)
                $g.DrawString('VOID',$font,$ink,($cx-37),288)
            }
            if($s -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Gray,620,180,76,75)}
            if($s -eq 'crop'){$g.FillRectangle([Drawing.Brushes]::White,24,200,46,140)}
        }
    }
    $bmp.Save((Join-Path $Directory ($s+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
}
$font.Dispose(); $pen.Dispose()

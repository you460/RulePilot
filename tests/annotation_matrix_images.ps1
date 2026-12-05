param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'plain','reordered','covered','alternate','reverse','conflict'){
    $bmp=[Drawing.Bitmap]::new(1120,810)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $ascii=[Drawing.Font]::new('Consolas',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.Brushes]::Black
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    
        $g.DrawString('证明文件 / 完整组件对应矩阵',$font,$brush,45,30)
        $axis=if($scene -eq 'reverse'){'组件编号为行，型号为列。实心点表示无记录。'}else{'组件编号为行，型号为列。实心点表示一条对应记录。'}
        $g.DrawString($axis,$font,$brush,55,98)
        $legend=if($scene -eq 'alternate'){'空白表示没有对应记录。'}elseif($scene -eq 'reverse'){'空白表示一条对应记录。'}elseif($scene -eq 'conflict'){'空白表示无记录；空白表示一条对应记录。'}else{'空白表示无记录；斜纹单元格不可读。'}
        $g.DrawString($legend,$font,$brush,55,154)
        foreach($y in 275,455,635){$g.FillRectangle([Drawing.Brushes]::DarkSlateGray,240,$y,764,2)}
        foreach($x in 240,620,1002){$g.FillRectangle([Drawing.Brushes]::DarkSlateGray,$x,275,2,362)}
        $c1,$c2=if($scene -eq 'reordered'){'R73','K82'}else{'K82','R73'}
        $r1,$r2=if($scene -eq 'reordered'){'B7','A2'}else{'A2','B7'}
        $g.DrawString($c1,$ascii,$brush,400,224)
        $g.DrawString($c2,$ascii,$brush,795,224)
        $g.DrawString($r1,$ascii,$brush,143,340)
        $g.DrawString($r2,$ascii,$brush,143,525)
        $x1,$x2=if($scene -eq 'matrix-swap'){802,418}else{418,802}
        $g.FillEllipse($brush,$x1,353,24,24)
        $g.FillEllipse($brush,$x2,540,24,24)
        if($scene -eq 'header'){$g.FillRectangle([Drawing.Brushes]::Gray,390,222,74,42)}
        if($scene -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Silver,622,457,380,178)}
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose();$ascii.Dispose();$pen.Dispose();$g.Dispose();$bmp.Dispose()
}

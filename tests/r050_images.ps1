param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
foreach($scene in 'reorder','swap','different','missing','extra','covered','duplicate','similar','first','second','header','cell','matrix','matrix-swap'){
    $bmp=[Drawing.Bitmap]::new(1120,810)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $ascii=[Drawing.Font]::new('Consolas',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $brush=[Drawing.Brushes]::Black
    $pen=[Drawing.Pen]::new([Drawing.Color]::DarkSlateGray,2)
    if($scene -in 'header','cell','matrix','matrix-swap'){
        $g.DrawString('证明文件 / 完整组件对应矩阵',$font,$brush,45,30)
        $g.DrawString('组件编号为行，型号为列。实心点表示一条对应记录。',$font,$brush,55,98)
        $g.DrawString('空白表示无记录；斜纹单元格不可读。',$font,$brush,55,154)
        foreach($y in 275,455,635){$g.FillRectangle([Drawing.Brushes]::DarkSlateGray,240,$y,764,2)}
        foreach($x in 240,620,1002){$g.FillRectangle([Drawing.Brushes]::DarkSlateGray,$x,275,2,362)}
        $g.DrawString('K82',$ascii,$brush,400,224)
        $g.DrawString('R73',$ascii,$brush,795,224)
        $g.DrawString('A2',$ascii,$brush,143,340)
        $g.DrawString('B7',$ascii,$brush,143,525)
        $x1,$x2=if($scene -eq 'matrix-swap'){802,418}else{418,802}
        $g.FillEllipse($brush,$x1,353,24,24)
        $g.FillEllipse($brush,$x2,540,24,24)
        if($scene -eq 'header'){$g.FillRectangle([Drawing.Brushes]::Gray,390,222,74,42)}
        if($scene -eq 'cell'){$g.FillRectangle([Drawing.Brushes]::Silver,622,457,380,178)}
    }else{
        $g.DrawString('证明文件 / 正面',$font,$brush,60,35)
        $g.FillRectangle([Drawing.Brushes]::Gainsboro,62,130,980,600)
        $g.FillRectangle([Drawing.Brushes]::White,138,194,790,410)
        $g.DrawRectangle($pen,138,194,790,410)
        $items=@(@('A2','K82'),@('B7','R73'))
        switch($scene){
            'reorder'{$items=@(@('B7','R73'),@('A2','K82'))}
            'swap'{$items=@(@('A2','R73'),@('B7','K82'))}
            'different'{$items[1][1]='R74'}
            'missing'{$items=,@('A2','K82')}
            'extra'{$items+=,@('C3','L55')}
            'duplicate'{$items[1][0]='A2'}
            'similar'{$items[0][1]='K0-82'}
            'first'{$items=,@('A2','K82')}
            'second'{$items=,@('B7','R73')}
        }
        for($i=0;$i -lt $items.Count;$i++){
            $y=220+($i*108)
            $g.DrawString($items[$i][0],$ascii,$brush,183,$y)
            $g.DrawString('→',$font,$brush,263,$y)
            $g.DrawString($items[$i][1],$ascii,$brush,348,$y)
            if($scene -eq 'covered' -and $i -eq 1){$g.FillRectangle([Drawing.Brushes]::Gray,342,$y,150,40)}
        }
    }
    $bmp.Save((Join-Path $Directory ($scene+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $font.Dispose();$ascii.Dispose();$pen.Dispose();$g.Dispose();$bmp.Dispose()
}

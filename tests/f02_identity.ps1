param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$ids=@{'pack-old'='K72';'pack-new'='B84';'pack-zero'='X0';'pack-one'='X1';'pack-oh'='XO';'pack-eye'='XI';'pack-blur'='X0';'pack-capped'='K72';'item-a'='5827';'item-b'='6378';'item-b-same'='5827';'item-b-blank'='';'item-b-mask'='6378';'item-a-again'='5827'}
$proofs=@('forward','reverse','list','multiple','undirected','covered')
foreach($name in (@($ids.Keys)+$proofs)){
    $bmp=[Drawing.Bitmap]::new(1250,760)
    $g=[Drawing.Graphics]::FromImage($bmp)
    $g.Clear([Drawing.Color]::White)
    $g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $font=[Drawing.Font]::new('Microsoft YaHei',30,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $glyph=[Drawing.Font]::new('Consolas',28,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
    $pen=[Drawing.Pen]::new([Drawing.Color]::Black,3)
    $black=[Drawing.Brushes]::Black
    $g.FillRectangle([Drawing.Brushes]::Gainsboro,50,38,1145,660)
    $isProof=$name -in $proofs
    $title=if($name -like 'pack-*'){'OUTER PACKAGE'}elseif($name -like 'item-a*'){'PRODUCT A'}elseif($name -like 'item-b*'){'PRODUCT B'}else{'证明文件'}
    $g.DrawString($title,$font,$black,110,79)
    if($isProof){
        $g.DrawString('第 1 页 / 共 1 页',$font,$black,110,150)
        $heading=if($name -eq 'list'){'CATALOG OF MODELS'}elseif($name -eq 'undirected'){'MODEL OPTIONS'}else{'OLD TO NEW REPLACEMENT'}
        $g.DrawString($heading,$font,$black,110,239)
    }
    $n=if($name -eq 'multiple'){2}else{1}
    for($i=0;$i -lt $n;$i++){
        $y=350+$i*135
        if($name -eq 'item-a-again'){$y+=24}
        $g.FillRectangle([Drawing.Brushes]::White,140,$y,895,102)
        $g.DrawRectangle($pen,140,$y,895,102)
        if($isProof){
            $lhs=if($name -eq 'reverse'){'B84'}else{'K72'}
            $rhs=if($name -eq 'reverse'){'K72'}elseif($i -eq 1){'Z67'}else{'B84'}
            $g.DrawString($lhs,$glyph,$black,215,($y+30))
            if($name -notin @('list','undirected')){$g.DrawString('TO',$glyph,$black,500,($y+30))}
            $g.DrawString($rhs,$glyph,$black,735,($y+30))
            if($name -eq 'covered'){$g.FillRectangle([Drawing.Brushes]::Gray,485,($y+22),110,60)}
        }else{
            $key=if($name -like 'pack-*'){'型号：'}else{'序列号'}
            $keyFont=if($name -like 'pack-*'){[Drawing.Font]::new('SimHei',32,[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)}else{$font}
            $g.DrawString($key,$keyFont,$black,185,($y+25))
            if($name -like 'pack-*'){$keyFont.Dispose()}
            $vx=if($name -like 'pack-*'){337}else{570}
            if($name -in @('pack-zero','pack-one','pack-oh','pack-eye','pack-blur')){
                # Fixed integer character cells, as on a monospace printed label.
                for($j=0;$j -lt 2;$j++){
                    $g.DrawString([string]$ids[$name][$j],$glyph,$black,($vx+15*$j),($y+30))
                }
            }else{$g.DrawString($ids[$name],$glyph,$black,$vx,($y+30))}
            if($name -match 'mask|capped'){$g.FillRectangle([Drawing.Brushes]::Gray,($vx-10),($y+18),165,60)}
            if($name -eq 'pack-blur'){
                # Remove the diagonal interior of the second character.
                $g.FillRectangle([Drawing.Brushes]::White,($vx+25),($y+41),6,11)
            }
        }
    }
    $bmp.Save((Join-Path $Directory ($name+'.png')),[Drawing.Imaging.ImageFormat]::Png)
    $pen.Dispose()
    $font.Dispose()
    $glyph.Dispose()
    $g.Dispose()
    $bmp.Dispose()
}

"""R015 bounded single-line quantity extraction for flat packaging labels."""
import re
import unicodedata

from app.rules.r015 import CountField
from .b001_extract import normalize, pixel_rows, recognize
from .count_geometry import align_text, anchors, contains, expand, frames, ink_bbox, occlusion, tokens, union
from .r050 import decode
from .r014 import separator
from .r041 import glyphs


def inspect_page(data, material, log):
    page=recognize(data,material)
    rows=pixel_rows(page)
    w,h=page['width'],page['height']
    double=recognize(data,material,[0,0,w,h])
    log.update(page={k:v for k,v in page.items() if k!='raster'},double=double,size=[w,h])
    def result(basis,box=None,value=None):
        source={k:material[k] for k in ('material_id','page_index')}
        if box:source['bbox']=normalize(box,w,h)
        log.update(basis=basis,value=value)
        return CountField(source=source,value=value,basis=basis)
    def locate(name):
        for o,scale in [(double,2),(page,1)]:
            bs=anchors(o,scale,name)
            if bs:return [align_text(rows,b) for b in bs]
        return []
    titles=locate('包装正面')
    caps=locate('件数')
    if len(titles)!=1 or len(caps)!=1 or not all(titles+caps):
        return result('包装或件数栏名未唯一定位')
    cap=caps[0];outer=frames(rows,titles[0]);inner=frames(rows,cap)
    if not outer or not inner or outer[0]==inner[0] or not contains(outer[0],inner[0]):
        return result('未确认完整的包装及字段标签边界',cap)
    panel=inner[0];ch=cap[3]-cap[1]
    lane=[cap[2]+2,max(panel[1]+2,cap[1]-ch//2),panel[2]-2,min(panel[3]-2,cap[3]+ch//2)]
    log.update(package=outer[0],panel=panel,caption=cap,lane=lane)
    ink=ink_bbox(rows,lane)
    if ink is None:
        if min(min(row[lane[0]:lane[2]]) for row in rows[lane[1]:lane[3]])>=240:
            return result('闭合标签内件数栏名可见，同行值区连续亮底',lane,'')
        return result('值区背景不清',lane)
    log['ink']=ink
    if occlusion(rows,ink):return result('值区有连续斜纹遮挡，无法确认原字',ink)
    if not (ink[1]<cap[3] and ink[3]>cap[1]):return result('墨迹与栏名不在同一行',ink)
    readings=[]
    for o,k in [(page,1),(double,2)]:
        ws=sorted([v for v in tokens(o,k) if contains(expand(lane,1),v['box'])],key=lambda a:a['box'][0])
        if not ws or not contains(expand(union([v['box'] for v in ws]),4),ink):
            # A short numeric token may disappear in either whole-page read.
            # The only ink in this fully bounded lane must decode as bare digits.
            crop=[max(lane[0],ink[0]-ch),lane[1],min(lane[2],ink[2]+ch),lane[3]]
            local=recognize(data,material,crop)
            local_text="".join(w["text"] for w in tokens(local,2))
            glyph_log=[]
            decoded=decode(rows,ink,[],glyph_log)
            log.update(local_number=local_text,digit_templates=glyph_log)
            region_reads=[local_text]
            for bitmap,scale in ((page,1),(double,2)):
                words=[v for v in tokens(bitmap,scale) if contains(expand(lane,1),v["box"])]
                if words and contains(expand(union([v["box"] for v in words]),4),ink):
                    region_reads.append("".join(v["text"] for v in sorted(words,key=lambda word:word["box"][0])))
            if not decoded:
                boxes=[b for b,_ in glyphs(rows,expand(ink,4))]
                symbols=[decode(rows,b,[],glyph_log) for b in boxes]
                if symbols and all(s and s.isascii() and s.isdigit() for s in symbols):
                    body=max(bb[3]-bb[1] for bb in boxes)
                    if all(b[0]-a[2]<=body*(.46 if "1" in symbols[i:i+2] else .30)
                           for i,(a,b) in enumerate(zip(boxes,boxes[1:]))):
                        decoded="".join(symbols)
            if decoded and decoded.isascii() and decoded.isdigit() and decoded in region_reads:
                return result("整个字段墨迹由独立模板与完整区域读数核实为纯数字，未见单位。",ink,decoded)
            return result('整页两尺度未完整读取值区',ink)
        if any(b['box'][0]-a['box'][2]>ch*.8 for a,b in zip(ws,ws[1:])):
            return result('同行有分离的读数，字段归属不明',ink)
        readings.append(''.join(v['text'] for v in ws))
    log['raw_values']=readings
    a,b=[unicodedata.normalize('NFKC',s) for s in readings]
    if a!=b:return result('两尺度读数冲突',ink)
    if a=='一套':return result('完整值区两读一致',ink,a)
    if not re.fullmatch(r'[-一]?[0-9]+(?:\.[0-9]+)?件?',a):
        return result('完整字面值未获验证',ink)
    # Use original image columns to check all numeric glyphs and punctuation independently.
    shapes=[box for box,_ in glyphs(rows,expand(ink,4))]
    bodyheight=max((v[3]-v[1] for v in shapes if v[3]>v[1]),default=0)
    if not bodyheight:return result('缺少原图字形',ink)
    prefix=a[:-1] if a.endswith('件') else a
    if len(shapes)<len(prefix) or (not a.endswith('件') and len(shapes)!=len(prefix)):
        return result('数值字形数与识读冲突',ink)
    nums=shapes[:len(prefix)]
    digits=[box for c,box in zip(prefix,nums) if c.isdigit()]
    top=min(g[1] for g in digits);height=max(g[3] for g in digits)-top
    if height<.52*ch or any(g[3]-g[1]<.52*ch for g in digits):return result('数字高度与栏名字高不符',ink)
    literal=''
    for c,(x,y,r,bt) in zip(prefix,nums):
        if c.isdigit():
            if bt-y<.7*height:return result('数字字形不足',ink)
            literal+=c
        else:
            strip=[row[x:r] for row in rows[y:bt]]
            symbol=separator(strip,(0,r-x),top-y,height)
            if (c in '-一' and symbol!='-') or (c=='.' and symbol!='.'):
                return result('负号或小数点原图形状未能确认',ink)
            literal+=symbol
    tail=shapes[len(prefix):]
    if a.endswith('件') and (not tail or any(v[0]-u[2]>.8*ch for u,v in zip(shapes,shapes[1:]))):
        return result('单位位置与数值未能绑定',ink)
    log['glyphs']=shapes
    return result('两尺度整行读数及原图数字、标点与单位范围核对',ink,literal+('件' if tail else ''))



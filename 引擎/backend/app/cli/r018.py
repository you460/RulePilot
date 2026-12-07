"""Locate paired language fields on the same bounded packaging label."""
import re

from app.rules.r018 import BilingualPage, NameField
from .b001_extract import normalize, pixel_rows, recognize
from .id_geometry import align_text, anchors, contains, expand, frames, ink_bbox, meet, occlusion, tokens, union

NAMES=('产品名称','Product Name')
def marks(ocr,scale,s):
    if s!='Product Name':return anchors(ocr,scale,s)
    found=[]
    for line in ocr['lines']:
        ws=tokens({'lines':[line]},scale)
        for i,v in enumerate(ws):
            if v['text']==s:found.append(v['box'])
            if v['text']=='Product' and i+1<len(ws) and ws[i+1]['text']=='Name':
                found.append(union([v['box'],ws[i+1]['box']]))
    return found
def short_han_probe(rows, cap, ink, material, log):
    """Read short, isolated Han values using adjacent copies of their own header as OCR context."""
    x,y,r,b=ink
    l,t,right,bottom=cap
    height=bottom-t
    if not (.65*height<=b-y<=1.3*height and .55*height<=r-x<=2.5*height):
        return False
    inside=[v for row in rows[y+(b-y)//4:b-(b-y)//4] for v in row[x+(r-x)//4:r-(r-x)//4]]
    if not inside or min(inside)>140 or max(inside)<220:
        return False
    # Only copies of source pixels are used. The header provides line context,
    # and exactly the same central source glyphs must be read in both layouts.
    import struct
    reads=[]
    for gap in (2,5):
        pad=16
        words=[(l,t,right,bottom),(x,y,r,b),(l,t,right,bottom)]
        canvas_h=max(bb[3]-bb[1] for bb in words)+2*pad
        canvas_w=sum(bb[2]-bb[0] for bb in words)+2*gap+2*pad
        canvas=[bytearray([255])*canvas_w for _ in range(canvas_h)]
        cursor=pad
        centers=[]
        for left,top,end,bot in words:
            dy=pad+(canvas_h-2*pad-(bot-top))//2
            for j in range(bot-top):
                canvas[dy+j][cursor:cursor+end-left]=rows[top+j][left:end]
            centers.append([cursor,dy,cursor+end-left,dy+bot-top])
            cursor+=end-left+gap
        stride=(3*canvas_w+3)//4*4
        raw=b"".join(b"".join(bytes([a])*3 for a in row)+bytes(stride-3*canvas_w) for row in reversed(canvas))
        bmp=struct.pack("<2sIHHI",b"BM",54+len(raw),0,0,54)+struct.pack("<IiiHHIIiiII",40,canvas_w,canvas_h,1,24,0,len(raw),0,0,0,0)+raw
        ocr=recognize(bmp,material,[0,0,canvas_w,canvas_h])
        central=centers[1]
        words_out=[w for w in tokens(ocr,2) if contains(expand(central,3),w["box"])]
        value="".join(w["text"] for w in words_out)
        if not re.fullmatch(r"[\u3400-\u9fff]{1,2}",value) or not contains(expand(union([w["box"] for w in words_out]),4),central):
            log["short_han_reads"]=reads+[dict(value=value,words=words_out)]
            return False
        reads.append(dict(value=value,words=words_out))
    log["short_han_reads"]=reads
    return reads[0]["value"]==reads[1]["value"]


def observe(data,m):
    o=recognize(data,m);pixels=pixel_rows(o);w,h=o['width'],o['height']
    s=recognize(data,m,[0,0,w,h]);log=dict(native=o,double=s,size=[w,h],fields={n:dict(state='unknown') for n in NAMES},edition=[])
    def stop(why):log['diagnostic']=why;return log
    candidates={}
    for name in (*NAMES,'双语版','中文版','英文版','商品资料','包装正面'):
        candidates[name]=[]
        for bitmap,k in [(s,2),(o,1)]:
            for box in marks(bitmap,k,name):
                ink=align_text(pixels,box)
                if ink and not any(meet(ink,prev) for prev in candidates[name]):candidates[name].append(ink)
    log['caption_candidates']=candidates
    if len(candidates['包装正面'])!=1:return stop('包装正面标识不能唯一定位')
    shell=frames(pixels,candidates['包装正面'][0])
    if not shell:return stop('包装四边未闭合，检查范围不完整')
    package=shell[0];log['package']=package
    located={n:[b for b in bs if contains(package,b)] for n,bs in candidates.items()}
    anchors_here=[b for n in (*NAMES,'双语版','中文版','英文版','商品资料') for b in located[n]]
    if not anchors_here:return stop('没有可定位的标签锚点')
    inner=[b for b in frames(pixels,anchors_here[0]) if b!=package and contains(package,b) and all(contains(b,v) for v in anchors_here)]
    if len(inner)!=1:return stop('未找到唯一完整的共同标签框')
    label=inner[0];log['label']=label
    log['edition']=[dict(text=n,box=b) for n in ('双语版','中文版','英文版') for b in located[n] if contains(label,b)]
    if any(len(located[n])>1 for n in NAMES):return stop('同名栏出现多次')
    if any(any(b!=label and contains(label,b) for b in frames(pixels,v)) for n in NAMES for v in located[n]):
        return stop('字段分处独立子框，不能确认属于同一记录')
    if all(located[n] for n in NAMES):
        a,b=[located[n][0] for n in NAMES]
        if min(a[3],b[3])>max(a[1],b[1]):return stop('两个字段同行，取值范围未获确认')
    masks=[expand(b,3) for n in ('双语版','中文版','英文版','商品资料') for b in located[n]]
    for n in NAMES:
        field=log['fields'][n]
        if not located[n]:continue
        cap=located[n][0];height=cap[3]-cap[1]
        lane=[cap[2]+1,max(label[1]+2,cap[1]-height),label[2]-2,min(label[3]-2,cap[3]+height)]
        if lane[0]>=lane[2]:continue
        field.update(caption=cap,lane=lane)
        masks.extend([expand(cap,2),lane]);ink=ink_bbox(pixels,lane);field['ink']=ink
        reads=[]
        for bitmap,k in [(o,1),(s,2)]:
            words=sorted((t for t in tokens(bitmap,k) if contains(expand(lane,1),t['box'])),key=lambda t:t['box'][0])
            reads.append(words)
        field['reads']=reads
        if ink is None:
            low=min(min(r[lane[0]:lane[2]]) for r in pixels[lane[1]:lane[3]])
            field['min_brightness']=low
            floor=232 if m.get("media_type")=="image/jpeg" else 240
            if low>=floor and not any(reads):field.update(state='empty',basis='完整栏名右侧为连续亮底且双读无词')
            continue
        patch=occlusion(pixels,ink)
        if patch:
            field.update(state='occluded',basis='值区存在有界斜纹遮挡，底层内容未知',patch=patch);continue
        if all(words and any(ch.isalnum() for t in words for ch in t['text']) and
               contains(expand(union([t['box'] for t in words]),5),ink) for words in reads):
            field.update(state='nonempty',basis='两尺度均读到文字且对应墨迹；仅确认非空')
    extra=[]
    for y in range(label[1]+2,label[3]-2):
        row=bytearray(pixels[y])
        for x,t,r,b in masks:
            if t<=y<b:row[x:r]=b'\xff'*(r-x)
        for m_ in re.finditer(rb'[\x00-\xaf]{2,}',row[label[0]+2:label[2]-2]):
            extra.append([label[0]+2+m_.start(),y,label[0]+2+m_.end(),y+1])
    log['unassigned_ink']=union(extra) if extra else None
    for n in NAMES:
        field=log['fields'][n]
        if not located[n] and not extra:
            field.update(state='absent',inspection=label,basis='闭合标签全范围检查后，缺该栏名且没有未归属墨迹')
        elif extra and field['state'] in ('empty','unknown'):
            field.update(state='unknown',basis='标签上尚有无法归属的印迹，不能确认空白或缺栏')
    for name,peer_name in (NAMES,NAMES[::-1]):
        field,peer=log["fields"][name],log["fields"][peer_name]
        ink=field.get("ink")
        if not ink or not field.get("caption") or not peer.get("ink") or extra or peer["state"]!="nonempty":
            continue
        cap=field["caption"]
        height=cap[3]-cap[1]
        if ink[0]>peer["ink"][0]+2*height:
            # A separately enclosed batch is independent of the name field.
            # Require both scale reads inside that same box and a blank name lane.
            reads=field["reads"]
            if all(words and re.fullmatch(r"批次[:：]?[A-Za-z0-9]+","".join(w["text"] for w in words)) for words in reads):
                boxes=frames(pixels,union([w["box"] for w in reads[0]]))
                if boxes and boxes[0]!=label and contains(label,boxes[0]) and contains(expand(boxes[0],1),ink):
                    field.update(state="empty",basis="名称值区亮底清晰，右侧墨迹唯一归属独立的批次框")
            continue
        if (name=="产品名称" and field["state"]=="unknown" and
                abs(ink[0]-peer["ink"][0])<=height and ink[1]<cap[3] and ink[3]>cap[1] and
                short_han_probe(pixels,cap,ink,m,field)):
            field.update(state="nonempty",basis="同列值区的原字与栏名同排复读，两次均确认短汉字读数")
    return log

def refine(data,material,log):
    fields=log['fields']
    for field,peer in ((fields[n],fields[p]) for n,p in (NAMES,NAMES[::-1])):
        ink=field.get('ink')
        if field['state'] not in ('nonempty','unknown') or not ink or not field.get('lane'):
            continue
        cap=field['caption']
        height=cap[3]-cap[1]
        other=peer.get('ink')
        if other and ink[0]>other[0]+height:
            field.update(state='unknown',basis='本行墨迹偏离另一栏值的起始列，归属未知')
            continue
        if field['state']=='nonempty' or log.get('unassigned_ink'):
            continue
        lane=field['lane']
        # Pad around visible glyphs while staying in the identified value lane.
        pad=height
        crop=[max(lane[0],ink[0]-pad),max(lane[1],ink[1]-pad),
              min(lane[2],ink[2]+pad),min(lane[3],ink[3]+pad)]
        raw=recognize(data,material,crop)
        mapped=[]
        for word in tokens(raw,2):
            mapped.append(dict(text=word['text'],box=[v+crop[i%2] for i,v in enumerate(word['box'])]))
        field['local']=dict(crop=crop,scale=2,raw=raw,source_words=mapped)
        if not mapped or not other:
            field['basis']='缺少局部文字或同标签另一行的值列位置佐证'
            continue
        native=field['reads'][0]
        def literal(words):return ''.join(w['text'] for w in words).replace(' ','')
        value=literal(mapped)
        aligned=abs(ink[0]-other[0])<=height and ink[1]<cap[3] and ink[3]>cap[1]
        coverage=contains(expand(union([w['box'] for w in mapped]),4),ink)
        if aligned and coverage and value.isalnum() and value==literal(native):
            field.update(state='nonempty',basis='同行栏名、同标签值列对齐，局部与原尺寸读数一致且覆盖墨迹')
        else:field['basis']='局部与原尺寸文字、墨迹覆盖或值列归属证据不足'


def inspect_page(data, material, log):
    observation = observe(data, material)
    refine(data, material, observation)
    for read in ("native", "double"):
        observation[read].pop("raster", None)
    log.update(observation)
    width, height = observation["size"]
    def source(box):
        out = dict(material_id=material["material_id"], page_index=material["page_index"])
        if box:
            out["bbox"] = normalize(box, width, height)
        return out
    fields = []
    for name, field in observation["fields"].items():
        box = field.get("ink") or field.get("lane") or field.get("inspection") or observation.get("label")
        fields.append(NameField(name=name, state=field["state"], source=source(box),
                                basis=field.get("basis", observation.get("diagnostic", "字段位置或读数未核清"))))
    return BilingualPage(source=source(observation.get("label")), fields=fields,
                         editions=[e["text"] for e in observation["edition"]],
                         localized=bool(observation.get("label")))

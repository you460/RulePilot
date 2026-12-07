"""Bind each printed date to its caption and measure both separators in the source raster."""
import re
from statistics import median
from .b001_extract import recognize, pixel_rows, normalize
from .r014 import separator
from .r016 import align_text, anchors, contains, expand, frames, ink_bbox, occlusion, tokens, union
from app.rules.r017 import DateLabel, Endpoint

NAMES=("启用日","截止日")

def read_value(rows, lane, reads, log):
    ink=ink_bbox(rows,lane)
    if not ink:
        bright=all(min(row[lane[0]:lane[2]])>=240 for row in rows[lane[1]:lane[3]])
        if bright and not any(reads):
            return "absent",None,lane,"已定位栏名，整条取值带清晰空白"
        return "unknown",None,lane,"取值带底色或读数未确认"
    patch=occlusion(rows,ink)
    if patch:
        log["occlusion"]=patch
        return "occluded",None,ink,"值区内有明确的不透明斜纹遮挡"
    def unknown():
        return "unknown",None,ink,"两尺度数字组、原像素分隔字形或完整字距未获确认"
    groups=[]
    for words in reads:
        if not words or not contains(expand(union([w["box"] for w in words]),4),ink):
            return unknown()
        # Do not concatenate separated digit tokens. Keep the full OCR words in the trace.
        numeric=[num for w in words for num in re.findall(r"[0-9]+",w["text"])]
        groups.append(numeric)
    reconciled=groups[0]!=groups[1] or len(groups[0])!=3
    if reconciled:
        # One scale may segment a month into two OCR tokens. Reconcile only
        # when both separator positions agree, then check every source glyph.
        parsed=[re.fullmatch(r"([0-9]+)[一./—–-]([0-9]+)[一./—–-]([0-9]+)",
                             "".join(w["text"] for w in words)) for words in reads]
        if all(parsed) and parsed[0].groups()==parsed[1].groups():
            groups=[list(m.groups()) for m in parsed]
    if groups[0]!=groups[1] or len(groups[0])!=3:
        return unknown()
    x,y,r,b=ink
    strip=[row[x:r] for row in rows[y:b]]
    occupied=bytes(any(row[i]<145 for row in strip) for i in range(r-x))
    spans=[m.span() for m in re.finditer(bytes([1])+b"+",occupied)]
    a,c,e=groups[0]
    sep_ids=(len(a),len(a)+len(c)+1)
    if len(spans)!=len(a+c+e)+2:
        return unknown()
    digits=[s for i,s in enumerate(spans) if i not in sep_ids]
    ys=[j for j,row in enumerate(strip) if any(min(row[l:h])<145 for l,h in digits)]
    height=max(ys)-min(ys)+1
    gaps=[l-h for (_,h),(l,_) in zip(spans,spans[1:])]
    signs=[separator(strip,spans[i],min(ys),height) for i in sep_ids]
    log.update(digit_groups=groups[0],glyph_spans=[[x+l,x+h] for l,h in spans],separator_shapes=signs,ink_height=height,gaps=gaps)
    # A split OCR token cannot establish whether a broad physical gap was whitespace.
    if reconciled and max(gaps)>.40*height:
        return unknown()
    if max(gaps)<=max(median(gaps)*2+2,height*.35) and signs==[None,None]:
        def long_bar(i):
            left,right=spans[i]
            levels=[j for j,row in enumerate(strip) if min(row[left:right])<145]
            return (right-left>=1.05*height and 1<=len(levels)<=.25*height and
                    .28<=(median(levels)-min(ys))/height<=.72 and
                    all(sum(v<145 for v in strip[j][left:right])>=.88*(right-left) for j in levels))
        if all(long_bar(i) for i in sep_ids):
            return "invalid_separator",None,ink,"双读数字组之间两根连续长横划的宽度均超过数字高度，与半角短横字形不符"
    if not all(signs) or max(gaps)>max(median(gaps)*2+2,height*.35):
        return unknown()
    return "read",a+signs[0]+c+signs[1]+e,ink,"两尺度年份、月份、日数字组相符；原图逐字形核对两个分隔符和字距"

def inspect_page(data,material,log):
    native=recognize(data,material)
    rows=pixel_rows(native)
    w,h=native["width"],native["height"]
    enlarged=recognize(data,material,[0,0,w,h])
    log.update(native=native,enlarged=enlarged,size=[w,h],fields={})
    src={k:material[k] for k in ("material_id","page_index")}
    def field(name,state,raw,box,basis):
        ref=dict(src,bbox=normalize(box,w,h)) if box else src
        return Endpoint(field=name,state=state,raw=raw,source=ref,basis=basis)
    def unresolved(reason):
        return DateLabel(fields=[field(k,"unknown",None,None,reason) for k in NAMES])
    titles=anchors(enlarged,2,"包装标签")
    packs=anchors(enlarged,2,"包装正面")
    if not packs:
        packs=anchors(native,1,"包装正面")
        log["package_anchor_scale"]="native"
    else:
        log["package_anchor_scale"]="enlarged"
    if len(packs)!=1 or len(titles)>1:
        return unresolved("包装正面或标签标题无法唯一定位")
    captions={}
    owners={}
    for name in NAMES:
        matches=anchors(enlarged,2,name)
        if len(matches)>1:
            return unresolved("同页出现多个同名日期栏，不能确定记录")
        if not matches:
            continue
        cap=align_text(rows,matches[0])
        if not cap:
            return unresolved("栏名缺少可定位墨迹")
        candidates=frames(rows,cap)
        local=[box for box in candidates if not contains(box,packs[0])
               and any(contains(outer,box) and contains(outer,packs[0]) for outer in candidates)]
        if not local:
            return unresolved("日期栏不在可定位的包装内框")
        captions[name]=cap
        owners[name]=local[0]
    log["caption_boxes"]=captions
    log["field_frames"]=owners
    def separate(reason):
        return DateLabel(fields=[field(k,"unknown",None,captions.get(k),reason) for k in NAMES])
    if not owners or len(set(map(tuple,owners.values())))!=1:
        return separate("日期栏的最内层闭合框不同或无法定位；不能拼接记录")
    label=next(iter(owners.values()))
    masks=[]
    if titles:
        title=align_text(rows,titles[0])
        if not title or not contains(label,title):
            return separate("标题与日期栏的闭合标签归属不一致")
        masks.append(expand(title,3))
        log["label_basis"]="包装正面内的闭合标签包围标题和已定位日期栏"
    else:
        # Without a label heading, require both exact captions independently in the
        # two reads and the same innermost closed frame under the package header.
        for name in NAMES:
            native_caps=anchors(native,1,name)
            if name not in captions or len(native_caps)!=1 or not contains(expand(captions[name],4),native_caps[0]):
                return separate("无标签标题，未取得两尺度同框双栏证据")
        log["label_basis"]="两尺度日期栏名唯一，归属同一最内闭合框，包装正面位于其外层"
    if len(captions)==2:
        upper,lower=sorted(captions.values(),key=lambda box:box[1])
        if upper[3]>=lower[1]:
            return separate("日期栏不在可分离的两行")
        # A long intervening rule can divide otherwise unframed records.
        width=label[2]-label[0]-6
        divider=next((y for y in range(upper[3],lower[1])
                      if any(m.end()-m.start()>=width*.8 for m in
                             re.finditer(rb"[\x00-\x91]+",rows[y][label[0]+3:label[2]-3]))),None)
        if divider is not None:
            log["record_divider_y"]=divider
            return separate("两栏之间有贯穿标签的记录分隔线，不能确认同一记录")
    log["label"]=label
    fields={}
    for name in NAMES:
        if name not in captions:
            continue
        cap=captions[name]
        fh=cap[3]-cap[1]
        lane=[cap[2]+2,max(label[1]+3,cap[1]-fh//2),label[2]-3,min(label[3]-3,cap[3]+fh//2)]
        reads=[sorted((v for v in tokens(o,k) if contains(expand(lane,1),v["box"])),key=lambda v:v["box"][0]) for o,k in ((native,1),(enlarged,2))]
        detail=log["fields"][name]=dict(caption=cap,lane=lane,native=reads[0],enlarged=reads[1])
        state,raw,box,basis=read_value(rows,lane,reads,detail)
        if not titles:
            basis=log["label_basis"]+"；"+basis
        masks.extend([expand(cap,3),expand(box,2)])
        fields[name]=field(name,state,raw,box,basis)
    if len(fields)<2:
        # Certify absence only on an otherwise clear label with one verified endpoint.
        complete=len(fields)==1 and next(iter(fields.values())).state=="read"
        if complete:
            for y in range(label[1]+3,label[3]-3):
                row=bytearray(rows[y])
                for l,t,r,b in masks:
                    if t<=y<b:
                        row[l:r]=bytes([255])*(r-l)
                if min(row[label[0]+3:label[2]-3])<235:
                    complete=False
                    break
        for name in NAMES:
            if name not in fields:
                fields[name]=field(name,"absent" if complete else "unknown",None,label,
                    "闭合标签仅见另一端，核对其余标签区域为清晰空白" if complete else "未读到栏名，不能确认完整清晰的缺栏")
    return DateLabel(fields=[fields[k] for k in NAMES])

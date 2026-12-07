"""Read package batch/spec fields and bind certificate model/spec rows by geometry."""
import re
import unicodedata
from app.rules.f09_spec import Entry,SpecPage
from .annotation_lines import page_box
from .b001_extract import encloses,lines_by_row,normalize,pixel_rows,pixels,recognize
from .f06_steps import thin_frame
from .r008 import clear_panel, jpeg_panel_clear
from .r035 import opaque_patch
from .r041 import glyphs
from .r050 import decode

NUMBER=r"[+-]?[0-9]+(?:\.[0-9]+)?"
VALUE=r"[^:|;；→]{1,96}"
PAIRS=[
    ("batch",r"(?:包装)?(?:数字)?批次(?:号|编号)[:]?(.+)"),
    ("spec",r"(?:包装|商品|产品)?规格[:]?(.+)"),
    ("interval",rf"(?:允许|证明|数字|有效|适用|批次号?)*(?:闭区间|区间|范围)[:]?\[?({NUMBER})\s*(?:至|到|~|–|—|,|-)\s*({NUMBER})\]?"),
    ("lower",rf"(?:批次号?|区间|批次区间)?(?:下限|起始值|最小值)[:]?({NUMBER})"),
    ("upper",rf"(?:批次号?|区间|批次区间)?(?:上限|终止值|最大值)[:]?({NUMBER})"),
]
PACKAGE={"包装正面","包装资料","包装标签","外包装","包装","包装资料/正面","包装规格"}
CERT={"证明文件","证明文件首页","证明首页","证书","证明","型号规格对照表","型号规格表","型号规格对应表"}


def norm(raw):
    return unicodedata.normalize("NFKC",raw).strip()


def join_words(items):
    phrase=""
    previous=None
    for value,b in items:
        if previous and b[0]-previous[2]>.20*max(b[3]-b[1],previous[3]-previous[1]):
            phrase+=" "
        phrase+=value
        previous=b
    return phrase


def reading(ocr,frame=None):
    """Reconstruct OCR word gaps in image coordinates before parsing named fields."""
    words=[]
    for line in ocr["lines"]:
        for word in line["words"]:
            x,y,w,h=word["rect"]
            words.append((norm(word["text"]),[round(x),round(y),round(x+w),round(y+h)]))
    out=[]
    for _,bounds in lines_by_row(ocr):
        box=pixels(bounds,ocr["width"],ocr["height"])
        items=sorted([(v,b) for v,b in words if encloses(box,b)],key=lambda pair:pair[1][0])
        phrase=join_words(items)
        if frame:
            items=[(v,page_box(normalize(b,ocr["width"],ocr["height"]),frame)) for v,b in items]
            box=page_box(bounds,frame)
        out.append((phrase,box,items))
    return out


def header(s):
    s=s.replace(" ","")
    if s in PACKAGE or s.startswith(("包装资料/","包装资料档案")):
        return "package"
    if s in CERT or s.startswith(("证明文件/","证明文件档案")):
        return "certificate"


def columns(lines):
    for s,_,words in lines:
        if re.fullmatch(r"(?:商品|产品|证明)?型号\|?(?:对应|证明|产品)?规格",s.replace(" ","")) and len(words)>=2:
            left=[b for v,b in words if "型" in v or "号" in v]
            right=[b for v,b in words if "规" in v or "格" in v]
            if left and right and left[-1][2]<right[0][0]:
                return (left[-1][2]+right[0][0])/2
    return None


def entry(s,words,kind,cut):
    # OCR-inserted spaces within Chinese field labels carry no value semantics.
    for label in ("包装规格","产品规格","商品规格","规格","型号","数字批次号","批次号","闭区间","区间","范围","下限","上限"):
        s=re.sub(r"\s*".join(label),label,s)
    s=re.sub(r"(规格|型号|批次号|区间|范围|下限|上限)\s*[:。·.]\s*",r"\1:",s)
    if kind=="certificate":
        pair=re.fullmatch(r"(?:型号\s*:?\s*)?([A-Za-z0-9][A-Za-z0-9 -]*?)\s*(?:[|;,，;]?\s*规格\s*:?|→|->|=>|:)\s*("+VALUE+r")",s)
        if pair:
            return ("mapping",pair[1].strip(),pair[2].strip())
        if cut and words and re.fullmatch(r"[A-Za-z0-9].*",s):
            left=[(v,b) for v,b in words if b[2]<cut]
            right=[(v,b) for v,b in words if b[0]>cut]
            if left and right and len(left)+len(right)==len(words):
                model=join_words(left)
                spec=join_words(right)
                if spec and re.fullmatch(r"[A-Za-z0-9 -]+",model):
                    return ("mapping",model,spec)
    for name,pattern in PAIRS:
        if (name in {"batch","spec"})!=(kind=="package"):
            continue
        candidate=s.strip() if name in {"spec","batch"} else s.replace(" ","")
        m=re.fullmatch(pattern,candidate)
        if m:
            if name=="interval" and ("[" in candidate)!=("]" in candidate):
                continue
            v=m[1].strip()
            if v:
                return (name,v,m[2] if name=="interval" else None)
    return None


def named_cells(words):
    joined=""
    offsets=[]
    for value,box in words:
        start=len(joined)
        joined+=value.replace(" ","")
        offsets.append((start,len(joined),box))
    spec=re.search("规格",joined)
    if not spec:
        return None
    def cell(start,end):
        while start<end and joined[start] in ":.,。·":
            start+=1
        bb=[b for lo,hi,b in offsets if lo>=start and hi<=end]
        if not bb or any(lo<start<hi or lo<end<hi for lo,hi,_ in offsets):
            return None
        return joined[start:end],[min(b[0] for b in bb),min(b[1] for b in bb),max(b[2] for b in bb),max(b[3] for b in bb)]
    model=re.match(r"(?:产品|证明)?型号",joined)
    return (cell(model.end(),spec.start()) if model else None,cell(spec.end(),len(joined)))


def glyph_value(rows,a,b,model,log):
    if not a or not b or not a[0] or not b[0]:
        return None
    merged_digit=None
    if model and len(a[0])!=len(b[0]):
        short,long=sorted((a[0],b[0]),key=len)
        dash=r"[-一–—·.]"
        if re.sub(dash,"",short)!=re.sub(dash,"",long):
            # One OCR character can cover both a hyphen and a digit.
            indices=[m.start() for m in re.finditer(dash+r"[0-9]",long)
                     if len(short)+1==len(long) and short[:m.start()]==long[:m.start()]
                     and short[m.start()+1:]==long[m.end():]
                     and "㐀"<=short[m.start()]<="鿿"]
            if len(indices)!=1:
                return None
            merged_digit=indices[0]+1
        a,b=(long,a[1]),(long,b[1])
    if len(a[0])!=len(b[0]):
        return None
    l,t=min(a[1][0],b[1][0]),min(a[1][1],b[1][1])
    r,bot=max(a[1][2],b[1][2]),max(a[1][3],b[1][3])
    pad=max(6,(bot-t)//3)
    band=[max(0,l-6),max(0,t-pad),min(len(rows[0]),r+6),min(len(rows),bot+pad)]
    boxes=[rect for rect,_ in glyphs(rows,band)]
    if len(boxes)!=len(a[0]):
        return None
    height=max(rect[3]-rect[1] for rect in boxes)
    value=""
    for i,(x,y,rect) in enumerate(zip(a[0],b[0],boxes,strict=True)):
        xl,yt,xr,yb=rect
        if model and x in "-一—–·." and y in "-一—–·.":
            baseline=max(c[3] for c in boxes)
            if not (xr-xl>=1.8*(yb-yt) and xr-xl<.78*height and .25*height<=baseline-yb<=.76*height):
                return None
            char="-"
        elif i==merged_digit:
            char=decode(rows,rect,[],log.setdefault("glyphs",[]))
            if char!=x:
                return None
            log.setdefault("model_digit_checks",[]).append(dict(digit=char,box=rect))
        elif model and x in "×Xx" and y in "×Xx" and "×" in (x,y):
            char=decode(rows,rect,[],log.setdefault("glyphs",[]))
            if char not in {"x","X"}:
                return None
        elif x==y and x.isascii() and (x.isalnum() or x in "-./"):
            char=x
        else:
            return None
        if i and not model:
            # Word boundaries depend on OCR scale; glyph edges do not.
            # Use unambiguous short joins or one visibly wider blank.
            gap=xl-boxes[i-1][2]
            # Rasterization can move a digit edge by one pixel. Keep the
            # existing minimum space width, even for adjacent digits.
            digit_join=(value[-1].isdigit() and char.isdigit() and
                        gap<=.25*height+1 and gap<.30*height)
            if gap>.25*height and not digit_join:
                if not .30*height<=gap<=.75*height:
                    return None
                value+=" "
        value+=char
    return value,[boxes[0][0],min(c[1] for c in boxes),boxes[-1][2],max(c[3] for c in boxes)]


def batch_value(data,material,rows,panel,box,s,z,log):
    """Both page reads identify the key. Inspect the printed suffix after its colon."""
    prefix=r"^(?:包装)?(?:数字)?批次(?:号|编号)"
    cleaned=[re.sub(prefix,"",v.replace(" ",""),count=1).lstrip(":。·.") for v in (s,z)]
    pad=max(7,(box[3]-box[1])//3)
    band=[panel[0],max(panel[1],box[1]-pad),panel[2],min(panel[3],box[3]+pad)]
    shapes=glyphs(rows,band)
    colons=[i for i,(b,runs) in enumerate(shapes) if i>=2 and len(runs)==2 and
            b[2]-b[0]<.45*(b[3]-b[1]) and all(end-start<=2*(b[2]-b[0]) for start,end in runs)]
    if len(colons)!=1:
        return None
    tail=[b for b,_ in shapes[colons[0]+1:]]
    if not tail:
        return None
    height=max(b[3]-b[1] for b in tail)
    baseline=max(b[3] for b in tail)
    value_box=[tail[0][0],min(b[1] for b in tail),tail[-1][2],baseline]
    l,t,r,b=tail[0]
    if r-l>=2*(b-t) and .24*height<=baseline-b<=.76*height and len(tail)>1:
        return ("invalid_batch","批次号数字前可见负号。",None),value_box
    if any(i and b[3]-b[1]<.32*height and baseline-b[3]<.18*height and b[2]-b[0]<.34*height
           for i,b in enumerate(tail[:-1])):
        return ("invalid_batch","批次号含位于数字间的小数点。",None),value_box
    if any(b[3]-b[1]<.65*height for b in tail):
        return None
    if any(b[0]-a[2]>.65*height for a,b in zip(tail,tail[1:])):
        return None
    if cleaned[0]!=cleaned[1] or not all(cleaned):
        region=[max(panel[0],value_box[0]-pad),max(panel[1],value_box[1]-pad),
                min(panel[2],value_box[2]+pad),min(panel[3],value_box[3]+pad)]
        crop=recognize(data,material,region)
        log.setdefault("batch_value_crops",[]).append(dict(region=region,lines=crop["lines"]))
        cleaned.extend(s.replace(" ","") for s,_,_ in reading(crop))
    for val in cleaned:
        if val.isascii() and val.isdigit() and len(val)==len(tail) and cleaned.count(val)>=2:
            return ("batch",val,None),value_box
    return None


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    def unknown(reason):
        return SpecPage(source=src,basis=reason)
    kind={"package_photos":"package","certificate_pages":"certificate"}.get(material["role"])
    if not kind:
        return unknown("材料角色不是包装或证明。")
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    lines=reading(page)
    titles=[b for s,b,_ in lines if header(s)==kind]
    if not titles or any(header(s) not in (None,kind) for s,_,_ in lines):
        return unknown("未确认材料角色与可见载体一致。")
    panel=next((f for b in titles if (f:=thin_frame(rows,b))),None)
    if not panel:
        frames={tuple(f) for s,b,words in lines if entry(s,words,kind,columns(lines)) and (f:=thin_frame(rows,b))}
        panel=list(frames.pop()) if len(frames)==1 else None
    if not panel or not encloses([1,1,w-1,h-1],panel):
        return unknown("载体边界或字段归属不清。")
    crop=recognize(data,material,panel)
    log["crop"]=dict(region=panel,lines=crop["lines"])
    local=reading(crop,panel)
    cut,local_cut=columns(lines),columns(local)
    inner=[panel[0]+4,panel[1]+4,panel[2]-4,panel[3]-4]
    mask=opaque_patch(rows,inner)
    if mask:
        log["mask_px"]=mask
    entries=[]
    explained=[]
    clear=not mask
    for s,b,words in lines:
        if not encloses(panel,b):
            clear &= header(s)==kind
            continue
        peers=[(v,box,ws) for v,box,ws in local if min(b[3],box[3])>max(b[1],box[1]) and min(b[2],box[2])>max(b[0],box[0])]
        if len(peers)!=1:
            clear=False
            continue
        z,q,ws=peers[0]
        box=[min(b[0],q[0]),min(b[1],q[1]),max(b[2],q[2]),max(b[3],q[3])]
        first,second=entry(s,words,kind,cut),entry(z,ws,kind,local_cut)
        cells,other_cells=named_cells(words),named_cells(ws)
        if cells and other_cells:
            spec=glyph_value(rows,cells[1],other_cells[1],False,log)
            if not spec and cells[1] and re.fullmatch(r"[0-9]+[A-Za-z]+",cells[1][0]):
                first=second=None
            if spec and kind=="package" and cells[0] is None:
                first=second=("spec",spec[0],None)
            if spec and kind=="certificate" and cells[0] and other_cells[0]:
                model=glyph_value(rows,cells[0],other_cells[0],True,log)
                if model:
                    first=second=("mapping",model[0],spec[0])
                    log.setdefault("paired_cells",[]).append(dict(model_px=model[1],spec_px=spec[1],model=model[0],spec=spec[0]))
        if kind=="package" and all(re.match(r"^(?:包装)?(?:数字)?批次(?:号|编号)",v.replace(" ","")) for v in (s,z)):
            observed=batch_value(data,material,rows,panel,box,s,z,log)
            if observed:
                first,value_box=observed
                second=first
                box=[min(box[0],value_box[0]),min(box[1],value_box[1]),max(box[2],value_box[2]),max(box[3],value_box[3])]
        if mask and min(box[2],mask[2])>max(box[0],mask[0]) and min(box[3],mask[3])>max(box[1],mask[1]):
            continue
        if first and first==second:
            name,val,other=first
            entries.append(Entry(kind=name,value=val,other=other,source=dict(src,bbox=normalize(box,w,h))))
        elif not (header(s)==header(z)==kind or cut and local_cut and columns([(s,b,words)]) and columns([(z,q,ws)])):
            clear=False
        explained.append(box)
    return SpecPage(source=dict(src,bbox=normalize(panel,w,h)),kind=kind,entries=entries,
                    complete=bool(clear and len(explained)==len(local) and jpeg_panel_clear(data,rows,panel,explained)),
                    basis="核对了载体标题、同页行位置和独立局部读数。")

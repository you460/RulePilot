"""Read a certificate card or a single-layer certificate using two OCR scales."""
import re
import unicodedata
from app.rules.f08_status import Mark,StatusPage
from app.rules.r048 import DateField
from .annotation_lines import page_box
from .b001_extract import (compact,encloses,lines_by_row,normalize,number_reading,pixel_rows,pixels,
                           recognize,status_mark)
from .certificate_pages import certificate_title
from .b001_extract import ADMIN
from .r026 import bounds,components
from .f06_steps import thin_frame
from .r008 import clear_panel, jpeg_panel_clear
from .r035 import opaque_patch
from .r041 import glyphs

NAMES={"有效起始日":"有效起始日","有效截止日":"有效截止日","有效开始日期":"有效起始日","有效截止日期":"有效截止日",
       "有效起始日期":"有效起始日","有效开始日":"有效起始日","有效结束日期":"有效截止日"}
KEY=re.compile("^("+"|".join(sorted(NAMES,key=len,reverse=True))+r")[:.。·]?")
STATE=re.compile(r"^(?:证书状态|证件状态|文件状态|证明状态|作废状态|记录状态|状态)[:,.。·]?")
DETAIL=re.compile(r"^(?:(?:材料编号|文件编号|证明编号|证书编号|覆盖型号|型号|文件版本|版本号?)[:.。·]?[A-Za-z0-9.·一-]+|"
                  r"(?:签发日|打印日期|登记日期)[:.。·]?[0-9.·一-]+|第[0-9]+页(?:/共[0-9]+页)?)$")


def text(raw):
    return compact(unicodedata.normalize("NFKC",raw))


def title(s):
    return certificate_title(s) or s in {"证明","证明首页","证明文件首页","证明文件正面","证书","证明书"}


def state(s):
    stripped=STATE.sub("",s)
    value=status_mark(stripped)
    if value:
        return "void" if value=="yes" else "active"
    if STATE.match(s) or stripped in {"作","废","待核","待确认"}:
        return "uncertain"
    return None


def ordinary(s,v):
    if s==v and DETAIL.fullmatch(s):
        return True
    # Match a known certificate key and a substantive value in both reads.
    key=r"(?:签发主体|主体名称|主体|签发机构|签发单位|申请人|申请单位|证明名称|产品名称|证书名称|文件名称|签发日期|签发日|打印日期|登记日期|证明版本|文件版本|证书版本|覆盖型号|型号|证书编号|材料编号|证明编号|证件编号|编号|版本)"
    form=re.compile(r"^("+key+r")[:.。·]?([A-Za-z0-9\u3400-\u9fff.·一/-]+)$")
    a,b=form.fullmatch(s),form.fullmatch(v)
    return bool(a and b and a[1]==b[1] and not any(re.search(r"废|[印章]|状态",v) for v in (a[2],b[2])))


def negation_glyph(rows,region):
    """Check the projected prefix in 未作废: two broad bars, shorter bar above."""
    shapes=glyphs(rows,region)
    if len(shapes)<3:
        return None
    box=shapes[-3][0]
    l,t,r,b=box
    w,h=r-l,b-t
    if w<12 or not .75<w/h<1.25:
        return None
    bars=[]
    for y in range(t,t+round(.65*h)):
        runs=[m.span() for m in re.finditer(rb"[\x00-\xa0]+",rows[y][l:r]) if m.end()-m.start()>.65*w]
        if len(runs)==1:
            a,z=runs[0]
            if bars and bars[-1][-1]==y-1:
                bars[-1][1]=max(bars[-1][1],z-a)
                bars[-1][2]=y
            else:
                bars.append([y,z-a,y])
    if (len(bars)==2 and .08*h<=bars[0][0]-t<.34*h and .35*h<=bars[1][0]-t<=.60*h
            and bars[0][1]+1<bars[1][1] and bars[1][1]>=.88*w):
        return box
    return None


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    def unresolved(reason):
        return StatusPage(source=src,basis=reason)
    if material["role"]!="certificate_pages":
        return unresolved("材料角色未指定为证明页。")
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    lines=[(text(raw),pixels(b,w,h)) for raw,b in lines_by_row(page)]
    headers=[b for s,b in lines if title(s)]
    if len(headers)!=1:
        return unresolved("未唯一识别证明页标题。")
    heading=headers[0]
    panel=thin_frame(rows,heading)
    if not panel:
        frames={tuple(f) for s,b in lines if b[1]>heading[3] and (KEY.match(s) or state(s) or DETAIL.fullmatch(s))
                and (f:=thin_frame(rows,b))}
        if len(frames)==1:
            panel=list(frames.pop())
    if not panel or not encloses([1,1,w-1,h-1],panel):
        return unresolved("证件区域缺少唯一完整的可见边界。")
    crop=recognize(data,material,panel)
    local=[(text(raw),page_box(b,panel)) for raw,b in lines_by_row(crop)]
    log["crop"]=dict(region=panel,lines=crop["lines"])
    inner=[panel[0]+4,panel[1]+4,panel[2]-4,panel[3]-4]
    l,t,r,bottom=inner
    stock=rows[t][l]
    panel_bg=None
    if 175<=stock<250 and all(rows[y][l:r].count(stock)>.95*(r-l) for y in (t,bottom-1)):
        table=bytes(255 if i==stock else i for i in range(256))
        rows=[row.translate(table) for row in rows]
    elif data.startswith(b"\xff\xd8\xff"):
        from statistics import median
        samples=list(rows[t][l:r])+list(rows[bottom-1][l:r])
        med=round(median(samples)) if samples else 255
        if 210<=med<=255 and sum(abs(v-med)<=5 for v in samples)>.92*len(samples):
            panel_bg=med
    patch=opaque_patch(rows,inner)
    if patch:
        log["mask_px"]=patch
    dates=[]
    marks=[]
    accounted=[]
    ink_masks=[]
    # Word boxes keep unexplained gaps between a field label and its value visible.
    words=[]
    for image,frame in ((page,None),(crop,panel)):
        for line in image["lines"]:
            for word in line["words"]:
                x,y,ww,hh=word["rect"]
                rect=[round(x),round(y),round(x+ww),round(y+hh)]
                words.append(page_box(normalize(rect,image["width"],image["height"]),frame) if frame else rect)
    clear=not patch
    for s,b in lines:
        if not encloses(panel,b):
            clear &= bool(title(s) or ADMIN.fullmatch(s) or re.fullmatch(r"运输记录[0-9]+批次备注[A-Za-z0-9]+",s))
            continue
        peers=[(v,q) for v,q in local if min(b[3],q[3])>max(b[1],q[1]) and min(q[2],b[2])>max(q[0],b[0])]
        if len(peers)!=1:
            clear=False
            continue
        v,q=peers[0]
        union=[min(b[0],q[0]),min(b[1],q[1]),max(b[2],q[2]),max(b[3],q[3])]
        hidden=patch and min(union[2],patch[2])>max(union[0],patch[0]) and min(union[3],patch[3])>max(union[1],patch[1])
        key,second=KEY.match(s),KEY.match(v)
        mark=state(s)
        if key:
            value=None
            if second and NAMES[key[1]]==NAMES[second[1]] and not hidden:
                proof=number_reading("start_date",dict(text=s[key.end():],bbox=normalize(b,w,h)),
                                     dict(text=v[second.end():]),rows,w,h)
                log.setdefault("date_proofs",[]).append(dict(field=NAMES[key[1]],**proof))
                value=proof.get("value")
            dates.append(DateField(name=NAMES[key[1]],source=ref(union),raw=s,value=value,
                                   basis="核对整页、局部读数及分隔符墨迹。" if value else "日期值未能核实。"))
            if not second or not re.fullmatch(r"[0-9.·。一-]+",s[key.end():]):
                clear=False
        elif mark or state(v):
            confirmed=mark if mark and state(v)==mark else "uncertain"
            if confirmed=="uncertain" and not hidden:
                pad=max(6,(union[3]-union[1])//3)
                region=[max(panel[0]+2,union[0]-pad),max(panel[1]+2,union[1]-pad),
                        min(panel[2]-2,union[2]+pad),min(panel[3]-2,union[3]+pad)]
                zoom=recognize(data,material,region)
                log.setdefault("status_crops",[]).append(dict(region=region,lines=zoom["lines"]))
                read=[text(raw) for raw,_ in lines_by_row(zoom)]
                if len(read)==1 and state(read[0]) in {"active","void"} and state(read[0]) in {mark,state(v)}:
                    # A disagreement on polarity cannot be resolved by voting.
                    if {mark,state(v)}!={"active","void"}:
                        confirmed=state(read[0])
                        s=read[0]
            if (confirmed=="uncertain" and not hidden and any(STATE.sub("",z)=="未作废" for z in (s,v))
                    and all(STATE.sub("",z).endswith("作废") and state(z)!="void" for z in (s,v))):
                pad=max(6,(union[3]-union[1])//2)
                region=[max(panel[0],union[0]-pad),max(panel[1],union[1]-pad),
                        min(panel[2],union[2]+pad),min(panel[3],union[3]+pad)]
                prefix=negation_glyph(rows,region)
                if prefix:
                    confirmed="active"
                    s="未作废"
                    log["negation_glyph_px"]=prefix
            marks.append(Mark(state="uncertain" if hidden else confirmed,source=ref(union),text=s))
        elif not ((title(s) and title(v)) or ordinary(s,v)):
            log.setdefault("unclassified",[]).append([s,v])
            clear=False
        accounted.append(union)
        if ordinary(s,v):
            masks=[word for word in words if encloses(union,word)]
            # Both OCR passes sometimes omit a printed colon. Account for its
            # two dots only when they immediately follow a transcribed word.
            margin=max(4,(union[3]-union[1])//3)
            band=[max(panel[0],union[0]-margin),max(panel[1],union[1]-margin),
                  min(panel[2],union[2]+margin),min(panel[3],union[3]+margin)]
            for glyph,runs in glyphs(rows,band):
                x,y,end,last=glyph
                width=end-x
                if (len(runs)==2 and width<=.28*(last-y) and
                        all(0<stop-start<=2*width for start,stop in runs) and
                        any(0<=x-word[2]<=max(4,3*width) and word[1]<=last and word[3]>=y for word in masks)):
                    masks.append(glyph)
            ink_masks.extend(masks)
            log.setdefault("ordinary_fields",[]).append(dict(reads=[s,v],word_boxes=masks))
        else:
            ink_masks.append(union)
    # Windows OCR deskews nearby rows. Bind actual touching glyph components
    # to the two-read boxes, leaving separate stamp ink unexplained.
    if clear and len(accounted)==len(local) and not clear_panel(rows,panel,ink_masks):
        parts=[bounds(g) for g in components([row[l:r] for row in rows[t:bottom]],re.compile(rb"[\x00-\xe7]+"))]
        aligned=[]
        for box in ink_masks:
            margin=max(3,(box[3]-box[1])//3)
            near=[box[0]-margin,box[1]-margin,box[2]+margin,box[3]+margin]
            for x,y,end,last in parts:
                glyph=[x+l,y+t,end+l,last+t]
                if encloses(near,glyph) and min(glyph[2],box[2])>max(glyph[0],box[0]) and min(glyph[3],box[3])>max(glyph[1],box[1]):
                    aligned.append(glyph)
        accounted_ink=[*ink_masks,*aligned]
    else:
        accounted_ink=ink_masks
    complete=bool(clear and len(accounted)==len(local) and jpeg_panel_clear(data,rows,panel,accounted_ink,background=panel_bg))
    return StatusPage(source=ref(panel),identified=True,complete=complete,dates=dates,marks=marks,
                      basis="完整证件区域已检查。" if complete else "已定位证件，但局部读数或可见范围仍不完整。")

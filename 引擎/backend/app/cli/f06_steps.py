"""Read one bounded instruction section twice, preserving physical row order."""
import re
import unicodedata

from app.rules.f06_steps import StepLine,StepPage
from .annotation_lines import page_box
from .b001_extract import encloses,enclosing_frame,lines_by_row,normalize,pixel_rows,pixels,recognize
from .r008 import clear_panel, jpeg_panel_clear
from .r035 import opaque_patch
from .r026 import bounds,components

HEADINGS={"组装说明","安装说明","使用说明","拆卸说明","收纳说明","说明书","组装步骤","安装步骤"}
PAGE_TITLES={"包装正面","外包装正面","包装说明","说明页","包装资料/正面"}


def thin_frame(rows, target):
    """A single dark pixel may form each edge of a closed printed rectangle."""
    x0,y0,x1,y1=target
    spans=re.compile(rb"[\x00-\xd2]{%d,}" % max(32,x1-x0))
    above={}
    for y,row in enumerate(rows):
        if y0<=y<y1:
            continue
        for m in spans.finditer(row):
            l,r=m.span()
            if not l<x0<x1<r:
                continue
            if y<y0:
                above[l,r]=y
            elif (l,r) in above:
                t=above[l,r]
                if all(v[l]<=210 and v[r-1]<=210 for v in rows[t:y+1]):
                    return [l,t,r,y+1]
    return None
BODY=re.compile(r"(?:[0-9]{1,3}[.、)]?[\u3400-\u9fff]{2,16}|(?:使用|收纳)时(?:不)?可拆卸)[。]?")


def printed(raw):
    # Windows OCR inserts word spaces around individual Han characters.
    return re.sub(r"(?<=[\u3400-\u9fff])\s+|\s+(?=[\u3400-\u9fff])","",
                  unicodedata.normalize("NFKC",raw).strip())


def inspect_page(data,material,log):
    source={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    def unresolved(reason):
        return StepPage(source=source,basis=reason)
    if material["role"] not in {"instruction_photos","package_photos"}:
        return unresolved("材料角色未指定为说明或包装。")
    w,h=page["width"],page["height"]
    lines=[(printed(text),pixels(box,w,h)) for text,box in lines_by_row(page)]
    def heading_type(text):
        parts=re.split(r"[/·|:：—\s]+",text.strip(":： "))
        if all(p in HEADINGS|PAGE_TITLES for p in parts):
            return next((p for p in parts if p in HEADINGS),parts[0])
        return None
    headings=[(s,b) for s,b in lines if heading_type(s) in HEADINGS]
    page_titles=[(s,b) for s,b in lines if heading_type(s) in PAGE_TITLES]
    titles=headings or page_titles
    if len(titles)!=1:
        return unresolved("说明标题未唯一定位。")
    title,heading=titles[0]
    panel=enclosing_frame(rows,[heading]) or thin_frame(rows,heading)
    # Some sheets print the heading just above the bordered text area.
    external=False
    if not panel:
        content=[b for s,b in lines if BODY.fullmatch(s) and b[1]>heading[3]]
        if content:
            panel=thin_frame(rows,content[0])
            external=bool(panel and heading[3]<=panel[1] and
                          panel[0]<=heading[0]<heading[2]<=panel[2] and
                          panel[1]-heading[3]<3*(heading[3]-heading[1]))
            if not external:
                panel=None
    if not panel or not encloses([2,2,w-2,h-2],panel):
        return unresolved("说明外框未完整显示。")
    crop=recognize(data,material,panel)
    log["crop"]=dict(region=panel,lines=crop["lines"])
    local=[(printed(raw),page_box(box,panel)) for raw,box in lines_by_row(crop)]
    first=[(s,b) for s,b in lines if encloses(panel,b)]
    stable=[]
    for text,box in first:
        matches=[b for s,b in local if text==s and min(b[3],box[3])>max(b[1],box[1])
                 and min(b[2],box[2])>max(b[0],box[0])]
        if len(matches)==1:
            stable.append((text,box))
    if external:
        pad=8
        title_region=[max(0,heading[0]-pad),max(0,heading[1]-pad),min(w,heading[2]+pad),min(h,heading[3]+pad)]
        title_read=recognize(data,material,title_region)
        log["heading_crop"]=title_read["lines"]
        if [printed(s) for s,_ in lines_by_row(title_read)]!=[title]:
            return unresolved("框上标题未获复读。")
    elif (title,heading) not in stable:
        return unresolved("标题未获同区复读。")
    inner=[panel[0]+4,panel[1]+4,panel[2]-4,panel[3]-4]
    left,top,right,bottom=inner
    shade=rows[top][left]
    panel_bg=None
    if (175<=shade<250 and all(rows[y][left:right].count(shade)>.95*(right-left)
                                for y in (top,bottom-1))):
        # White-balance only the verified flat stock colour for residual-ink checks.
        table=bytes(255 if value==shade else value for value in range(256))
        rows=[row.translate(table) for row in rows]
    elif data.startswith(b"\xff\xd8\xff"):
        from statistics import median
        samples=list(rows[top][left:right])+list(rows[bottom-1][left:right])
        med=round(median(samples)) if samples else 255
        if 210<=med<=255 and sum(abs(v-med)<=5 for v in samples)>.92*len(samples):
            panel_bg=med
    patch=opaque_patch(rows,inner)
    if patch:
        log["mask_px"]=patch
    # Windows OCR can deskew the line coordinates. Associate actual connected ink
    # with a twice-read row before citing its box or certifying empty space.
    l,t,r,b=inner
    ink=[bounds(s) for s in components([line[l:r] for line in rows[t:b]],re.compile(rb"[\x00-\xe0]+"))]
    parts=[[x+l,y+t,end+l,bottom+t] for x,y,end,bottom in ink]
    aligned=[]
    for text,box in stable:
        margin=max(2,(box[3]-box[1])//3)
        near=[x-margin for x in box[:2]]+[x+margin for x in box[2:]]
        matched=[part for part in parts if encloses(near,part) and min(part[2],box[2]+2)>max(part[0],box[0]-2)]
        if matched:
            aligned.append((text,[min(p[0] for p in matched),min(p[1] for p in matched),
                                  max(p[2] for p in matched),max(p[3] for p in matched)]))
    records=[]
    accepted=0
    for text,box in aligned:
        clauses=[s for s in re.split(r"[;；。,，]",text) if s]
        if box[1]<=heading[3] or not clauses or not all(BODY.fullmatch(s) for s in clauses):
            continue
        if patch and min(patch[2],box[2])>max(patch[0],box[0]) and min(patch[3],box[3])>max(patch[1],box[1]):
            continue
        accepted+=1
        for clause in clauses:
            records.append(StepLine(text=clause,source=dict(source,bbox=normalize(box,w,h))))
    # Page headings can identify a carrier without being part of the instruction.
    outside=[s for s,b in lines if not encloses(panel,b) and (s,b)!=(title,heading)]
    recognized=sum(bool(heading_type(s)) for s,_ in stable)
    complete=(not patch and accepted+recognized==len(stable)==len(first)==len(local)
              and all(s in PAGE_TITLES for s in outside)
              and jpeg_panel_clear(data,rows,panel,[b for _,b in aligned],background=panel_bg))
    has_steps=any(re.fullmatch(r"[0-9]{1,3}[.、)]?(连接底座|固定主体|检查连接)",r.text) for r in records)
    section="组装说明" if heading_type(title) in {"组装说明","组装步骤","安装说明","安装步骤"} or has_steps else title
    unresolved_number=any(re.match(r"[0-9]",s) and (s,b) not in stable for s,b in first)
    return StepPage(source=dict(source,bbox=normalize(panel,w,h)),section=section,lines=records,
                    complete=bool(complete),uncertain_steps=bool(patch or unresolved_number),
                    basis="标题、边框和全部行已复读。" if complete else "说明内存在遮挡、未解释内容或复读分歧。")

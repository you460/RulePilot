"""Inspect a visibly identified package face and retain page-local icon coordinates."""
import math
import re

from app.rules.f05_shapes import Icon, ShapePage
from .b001_extract import encloses, enclosing_frame, normalize, pixel_rows, recognize
from .count_geometry import align_text
from .r026 import bounds, components, is_disk, is_ring

TITLES = {"包装正面":"front","包装背面":"back","外包装":"package","外包装/正面":"front",
          "包装资料/正面":"front","外包装/背面":"back","PACKAGEFRONT":"front",
          "PACKAGEBACK":"back","OUTERPACKAGE":"package"}
VOID = {"作废","VOID"}
DARK = re.compile(b"\x01+")


def intersection(a, b):
    return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]


def rectangular_outline(spans, box):
    l,t,r,b = box
    bands = {}
    for y,a,z in spans:
        bands.setdefault(y,[]).append((a,z))
    inside = []
    for y,parts in bands.items():
        if parts[0][0]!=l or parts[-1][1]!=r or len(parts)>2:
            return False
        if len(parts)==2:
            inside.append((y,parts[0][1],parts[1][0]))
    return bool(inside and len(inside)==inside[-1][0]-inside[0][0]+1
                and t<inside[0][0]<=inside[-1][0]<b-1
                and len({(a,z) for _,a,z in inside})==1)


def square(spans, box):
    l,t,r,b = box
    if abs((r-l)-(b-t)) > max(2,.045*(r-l)):
        return False
    area = sum(z-a for _,a,z in spans)
    return area >= .99*(r-l)*(b-t) or rectangular_outline(spans,box)


def arc(spans, box):
    l,t,r,b = box
    width,height = r-l,b-t
    if min(width,height)<18 or max(width,height)>1.15*min(width,height):
        return False
    cx,cy=(r+l)/2,(b+t)/2
    bins=set()
    for y,a,z in spans:
        for x in range(a,z):
            dx,dy=(x+.5-cx)*2/width,(y+.5-cy)*2/height
            if not .66<math.hypot(dx,dy)<1.09:
                return False
            bins.add(int((math.atan2(dy,dx)+math.pi)*36/(2*math.pi))%36)
    # An unmistakable single gap, with the remainder of the circumference present.
    return 24<=len(bins)<=33 and sum((k-1)%36 not in bins for k in bins)==1


def filled_star(spans, box):
    """Fit a five-tip polygon to the full ink silhouette, including all five valleys."""
    area=sum(z-a for _,a,z in spans)
    cx=sum((a+z)/2*(z-a) for _,a,z in spans)/area
    cy=sum((y+.5)*(z-a) for y,a,z in spans)/area
    pts=[(x,y+.5) for y,a,z in spans for x in (a+.5,z-.5)]
    px,py=max(pts,key=lambda p:(p[0]-cx)**2+(p[1]-cy)**2)
    radius=math.hypot(px-cx,py-cy)+.5
    if radius<9:
        return False
    angle=math.atan2(py-cy,px-cx)
    # Polygon area determines the inner radius from the five equal triangular lobes.
    inner=area/(5*radius*math.sin(math.pi/5))
    if not .30<inner/radius<.65:
        return False
    vertices=[(cx+rad*math.cos(angle+i*math.pi/5),cy+rad*math.sin(angle+i*math.pi/5))
              for i in range(10) for rad in [inner if i%2 else radius]]
    scan={}
    for y,a,z in spans:
        scan.setdefault(y,[]).append((a,z))
    overlap=predicted=0
    for y in range(math.floor(cy-radius),math.ceil(cy+radius)):
        hits=[]
        for (x1,y1),(x2,y2) in zip(vertices,vertices[1:]+vertices[:1]):
            if min(y1,y2)<=y+.5<max(y1,y2):
                hits.append(x1+(x2-x1)*(y+.5-y1)/(y2-y1))
        hits.sort()
        for left,right in zip(hits[::2],hits[1::2]):
            predicted+=right-left
            overlap+=sum(max(0,min(right,z)-max(left,a)) for a,z in scan.get(y,()))
    return overlap/(area+predicted-overlap)>.88


def star(spans,box):
    if filled_star(spans,box):
        return "star"
    l,t,r,b=box
    # On bounded components, fill a single enclosed hole and retest the outer silhouette.
    if (r-l)*(b-t)>250000:
        return None
    mask=[bytearray([1])*(r-l+2) for _ in range(b-t+2)]
    for y,a,z in spans:
        mask[y-t+1][a-l+1:z-l+1]=bytes(z-a)
    holes=[c for c in components(mask,DARK,diagonal=False)
           if c[0][0]!=0 and c[-1][0]!=len(mask)-1]
    if len(holes)==1:
        filled=spans+[(y+t-1,a+l-1,z+l-1) for y,a,z in holes[0]]
        if filled_star(filled,box):
            return "outline_star"
    return None


def dark_silhouette(rows, spans):
    """Allow a one-pixel antialias fringe; retain gray interior patches as unknown."""
    ink = []
    for y,left,right in spans:
        strip = rows[y][left:right]
        for match in re.finditer(rb"[\x00-\x78]+",strip):
            ink.append((y,left+match.start(),left+match.end()))
        if max(strip) <= 120:
            continue
        for match in re.finditer(rb"[\x79-\xee]+",strip):
            for x in range(left+match.start(),left+match.end()):
                if all(min(row[max(0,x-1):x+2])>120 for row in rows[max(0,y-1):y+2]):
                    return None
    return ink or None


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    def unknown(reason):
        return ShapePage(source=src,face="unknown",complete=False,icons=[],basis=reason)
    if material["role"]!="package_photos":
        return unknown("材料角色不属于包装图。")
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    log["ocr"]=ocr
    w,h=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    lines=[]
    for line in ocr["lines"]:
        words=[word["rect"] for word in line["words"]]
        if words:
            box=[round(min(x for x,y,a,b in words)),round(min(y for x,y,a,b in words)),
                 round(max(x+a for x,y,a,b in words)),round(max(y+b for x,y,a,b in words))]
            lines.append(("".join(line["text"].split()).upper(),align_text(rows,box) or box))
    titles=[(text,box) for text,box in lines if text in TITLES]
    if len(titles)!=1:
        return unknown("未确认唯一的包装检查面。")
    title,caption=titles[0]
    frame=enclosing_frame(rows,[caption])
    if not frame or min(frame[:2])<1 or frame[2]>=w or frame[3]>=h:
        return unknown("包装面四边未完整展示。")
    l,t,r,b=frame
    inner=[l+4,t+4,r-4,b-4]
    icons=[]
    parts=[]
    void_boxes=[]
    ignore=[caption]
    for text,box in lines:
        if text in VOID and encloses(inner,box):
            label=enclosing_frame(rows,[box])
            if label and tuple(label)!=tuple(frame):
                void_boxes.append((label,box))
                ignore.append(box)
    def padded(box):
        a,y,z,end=box
        return [a-3,y-3,z+3,end+3]
    # Account for every visible nonwhite component. Mid-gray marks never
    # become confirmed black symbols; a residual patch can conceal more ink.
    for spans in components(rows,re.compile(rb"[\x00-\xee]+")):
        box=bounds(spans)
        if not intersection(inner,box) or encloses(box,frame):
            continue
        if any(encloses(padded(bb),box) for bb in ignore):
            continue
        if any(max(abs(x-y) for x,y in zip(box,bb))<=4 for bb,_ in void_boxes) and rectangular_outline(spans,box):
            continue
        parts.append((spans,box))
    consumed=set()
    complete=True
    for index,(spans,box) in enumerate(parts):
        if index in consumed:
            continue
        if not encloses(inner,box) or min(box[2]-box[0],box[3]-box[1])<8:
            log.setdefault("uncertain_px",[]).append(box)
            complete=False
            continue
        # Gray occluders and nonuniform symbols are left unresolved.
        spans=dark_silhouette(rows,spans)
        if not spans:
            log.setdefault("uncertain_px",[]).append(box)
            complete=False
            continue
        box=bounds(spans)
        kind=detail=None
        if is_ring(spans,box):
            nested=[j for j,(_,bb) in enumerate(parts) if j!=index and encloses(box,bb)]
            if any(intersection(box,bb) for bb in ignore):
                complete=False
                continue
            if not nested:
                kind="ring"
            else:
                texts=[bb for raw,bb in lines if encloses(box,bb) and
                       re.fullmatch(r"[A-Z0-9\u4e00-\u9fff]+",raw)
                       and all(encloses(padded(bb),parts[j][1]) for j in nested)
                       and all(max(rows[y][a:z])<=120 for j in nested for y,a,z in parts[j][0])]
                if len(texts)==1:
                    kind,detail="inscribed",ref(texts[0])
                    consumed.update(nested)
        elif is_disk(spans,box):
            kind="disk"
        elif square(spans,box):
            kind="square"
        elif arc(spans,box):
            kind="arc"
        else:
            kind=star(spans,box)
        if not kind:
            log.setdefault("uncertain_px",[]).append(box)
            complete=False
            continue
        if kind=="star":
            labels=[(bb,status) for bb,status in void_boxes if encloses(bb,box)]
            if len(labels)==1 and sum(encloses(labels[0][0],bb) for _,bb in parts)==1:
                kind,detail="void_star",ref(labels[0][1])
        icons.append(Icon(kind=kind,source=ref(box),detail=detail))
    if any(not any(i.kind=="void_star" and i.detail.bbox==ref(status)["bbox"] for i in icons)
           for _,status in void_boxes):
        complete=False
    log.update(frame_px=frame,caption_px=caption,closed_scope=complete)
    return ShapePage(source=ref(frame),face=TITLES[title],complete=complete,icons=icons,
                     basis="包装面的四边和内部墨迹已核查。" if complete else "包装面内有遮挡或未识别墨迹。")


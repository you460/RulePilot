"""Measure connected ink, straight sides, enclosed background and solid disks."""
import math
import re

from app.rules.r026 import Dot, Mark
from .b001_extract import enclosing_frame, encloses, lines_by_row, normalize, pixel_rows, pixels, recognize

INK = re.compile(rb"[\x00-\x78]+")
WHITE = re.compile(rb"\x00+")


def components(rows, pattern, diagonal=True):
    """Run-length components. Each span is (row, inclusive left, exclusive right)."""
    parents, spans, previous = [], [], []
    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    for y, row in enumerate(rows):
        current = []
        start = 0
        for match in pattern.finditer(row):
            l,r = match.span()
            i = len(parents)
            parents.append(i)
            spans.append((y,l,r))
            current.append((l,r,i))
            while start < len(previous) and previous[start][1] <= l-int(diagonal):
                start += 1
            j = start
            while j < len(previous) and previous[j][0] < r+int(diagonal):
                parents[root(previous[j][2])] = root(i)
                j += 1
        previous = current
    groups = {}
    for i, span in enumerate(spans):
        groups.setdefault(root(i),[]).append(span)
    return list(groups.values())


def bounds(spans):
    return [min(l for _,l,_ in spans),spans[0][0],max(r for _,_,r in spans),spans[-1][0]+1]


def cross(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def triangle(spans, box):
    l,t,r,b = box
    if min(r-l,b-t)<18:
        return None
    points = [(x,y) for y,left,right in spans for x in (left,right-1)]
    a = max(points,key=lambda p:math.dist(points[0],p))
    bpt = max(points,key=lambda p:math.dist(a,p))
    c = max(points,key=lambda p:abs(cross(a,bpt,p)))
    vertices = [a,bpt,c] if cross(a,bpt,c)>0 else [a,c,bpt]
    edges = list(zip(vertices,vertices[1:]+vertices[:1]))
    lengths = [math.dist(i,j) for i,j in edges]
    area2 = abs(cross(a,bpt,c))
    if not min(lengths) or area2/max(lengths)<10:
        return None
    width = sum(r-l for _,l,r in spans)/sum(lengths)
    if width < .7 or width > area2/max(lengths)*.10:
        return None
    margin = max(2, 1.7*width)
    for p in points:
        distances = [abs(cross(i,j,p))/length for (i,j),length in zip(edges,lengths)]
        if min(distances)>margin:
            return None
    # Sample every edge along its length, including a horizontal base whose
    # scanline endpoints alone would undercount coverage.
    l,t,r,b = box
    raster = [bytearray(r-l+2) for _ in range(b-t+2)]
    for y,left,right in spans:
        raster[y-t+1][left-l+1:right-l+1]=b"\x01"*(right-left)
    for (i,j),length in zip(edges,lengths):
        rad = math.ceil(margin)
        hits = 0
        for k in range(math.ceil(length)+1):
            u = k/math.ceil(length)
            x,y = round(i[0]+u*(j[0]-i[0]))-l+1,round(i[1]+u*(j[1]-i[1]))-t+1
            hits += any(1 in row[max(0,x-rad):x+rad+1] for row in raster[max(0,y-rad):y+rad+1])
        if hits/(math.ceil(length)+1)<.72:
            return None
    cx = round(sum(p[0] for p in vertices)/3)-l+1
    cy = round(sum(p[1] for p in vertices)/3)-t+1
    spaces = components(raster,WHITE,diagonal=False)
    if len(spaces)>2:
        return None
    for space in spaces:
        if any(y==cy and left<=cx<right for y,left,right in space):
            return vertices, space[0][0]!=0, margin
    return None


def is_disk(spans,box):
    l,t,r,b = box
    w,h = r-l,b-t
    if min(w,h)<5 or max(w,h)>1.22*min(w,h) or len(spans)!=h:
        return False
    # Every row must be a single filled chord consistent with a sampled disk.
    for y,left,right in spans:
        dy=(y+.5-(t+b)/2)/(h/2)
        half=w/2*math.sqrt(max(0,1-dy*dy))
        tol=max(1.6,.10*w)
        if abs(left-((l+r)/2-half))>tol or abs(right-((l+r)/2+half))>tol:
            return False
    return .67 <= sum(v-u for _,u,v in spans)/(w*h) <= .88


def is_ring(spans, box):
    silhouette, hole = [], []
    for y,left,right in spans:
        if silhouette and silhouette[-1][0]==y:
            _,start,end = silhouette[-1]
            if hole and hole[-1][0]==y:
                return False
            hole.append((y,end,left))
            silhouette[-1]=(y,start,right)
        else:
            silhouette.append((y,left,right))
    if not hole or not is_disk(silhouette,box):
        return False
    inner=bounds(hole)
    l,t,r,b=box
    return (abs(inner[0]+inner[2]-l-r)<=3 and abs(inner[1]+inner[3]-t-b)<=3
            and is_disk(hole,inner))


"""A bounded residual test for a previously classified triangle and its flat inspection panel."""
from collections import Counter

def clear_jpeg_edge_noise(data,rows,residual,inner,frame,background,has_outline):
    if not data.startswith(b'\xff\xd8\xff') or not has_outline:
        return False
    x0,y0,x1,y1=inner
    h,w=len(rows),len(rows[0])
    hist=Counter()
    for row in residual[::8]:hist.update(row[::8])
    level,count=hist.most_common(1)[0]
    if level<210 or abs(level-background)>8 or count<.85*hist.total():
        return False
    high_contrast=set()
    # An MCU may carry luminance or subsampled chroma ringing from a real boundary.
    for y in range(y0//16*16,min(h,((y1+15)//16)*16)):
        for bx in range(x0//8,(x1+7)//8):
            if min(rows[y][8*bx:8*bx+8])<=120:
                high_contrast.add((bx,y//8))
    # The independently detected rectangular ruling is often light grey rather than black.
    l,t,r,b=frame
    for x in range(l//8,(r-1)//8+1):
        high_contrast.update(((x,t//8),(x,(b-1)//8)))
    for y in range(t//8,(b-1)//8+1):
        high_contrast.update(((l//8,y),((r-1)//8,y)))
    blocks={(x//2,y//2) for x,y in high_contrast}
    # A coherent pale patch can hide a mark. Retain it even when adjacent to a real edge.
    previous=[]
    for yy,row in enumerate(residual):
        runs=set();last=0;run=0;y=y0+yy
        for xx,v in enumerate(row):
            d=v-level
            if abs(d)<=3:
                last=run=0;continue
            x=x0+xx
            if abs(d)>20 or (x//16,y//16) not in blocks or (abs(d)>8 and (x//8,y//8) not in high_contrast):
                return False
            sign=1 if d>0 else -1
            run=run+1 if sign==last else 1;last=sign
            if run>=4:runs.add((xx,sign))
        previous.append(runs)
        if len(previous)==4:
            if set.intersection(*previous):return False
            previous.pop(0)
    return True


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    def unknown(basis,box=None):
        return Mark(source=ref(box) if box else src,dots=[],basis=basis)
    shapes=[(s,bounds(s)) for s in components(rows,INK)]
    candidates=[]
    for spans,box in shapes:
        geometry=triangle(spans,box)
        if geometry:
            candidates.append((spans,box,geometry))
    caption=None
    if len(candidates)==1:
        outline,box,(vertices,closed,margin)=candidates[0]
    elif not candidates:
        titles=[pixels(b,w,h) for text,b in lines_by_row(page) if "".join(text.split())=="三角点标"]
        if len(titles)!=1:
            return unknown("未能定位可完整核验的三角点标区域。")
        box=titles[0]
        pad=math.ceil((box[3]-box[1])*.18)
        caption=[max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
        outline,vertices,closed,margin=None,[],None,0
    else:
        return unknown("发现多个候选图形，目标区域无法唯一定位。")
    panel=enclosing_frame(rows,[box])
    log.update(vertices_px=vertices,border_px=box if outline else None,closed=closed,panel_px=panel,caption_px=caption)
    if not panel:
        return unknown("图案周围可完整检视的区域未确认。",box)
    left,top,right,bottom=panel
    # Walk past the rectangular frame itself. Require a light, uniform field
    # around the mark, so a patch or incomplete shape cannot certify absence.
    x0,x1=left+3,right-3
    y0,y1=top+3,bottom-3
    if x1<=x0 or y1<=y0:
        return unknown("图形区域过小。",panel)
    inner=[x0,y0,x1,y1]
    if not encloses(inner,box):
        return unknown("边迹与检查区域边缘相接。",panel)
    background=rows[y0][x0]
    if background<210:
        return unknown("背景或遮挡边界未确认。",panel)
    # A corner next to a ruling can be darkened by JPEG ringing. Replacing classified
    # ink by that biased corner colour would itself draw a false low-contrast patch.
    if data.startswith(b"\xff\xd8\xff") and outline is not None and min(x1-x0,y1-y0)>32:
        samples = Counter()
        for sample_row in rows[y0+12:y1-12:8]:
            samples.update(sample_row[x0+12:x1-12:8])
        level, count = samples.most_common(1)[0]
        if level >= 210 and count >= .85*samples.total():
            background = level
    residual=[bytearray(row[x0:x1]) for row in rows[y0:y1]]
    dots=[]
    rings=[]
    edges=list(zip(vertices,vertices[1:]+vertices[:1]))
    for spans,bb in shapes:
        if not encloses(inner,bb):
            continue
        is_caption=caption and encloses(caption,bb)
        ring=is_ring(spans,bb) if spans is not outline and not is_caption else False
        if ring:
            rings.append(ref(bb))
        elif spans is not outline and not is_caption:
            if not is_disk(spans,bb):
                log["unclassified_px"]=bb
                return unknown("图形区域内存在未识别墨迹或遮挡。",panel)
            points=[(x,y) for y,l,r in spans for x in (l,r-1)]
            ranges=[]
            for a,b in edges:
                ds=[cross(a,b,p)/math.dist(a,b) for p in points]
                ranges.append((min(ds),max(ds)))
            position="inside" if ranges and all(lo>margin for lo,_ in ranges) else (
                "outside" if any(hi < -margin for _,hi in ranges) else "uncertain")
            dots.append(Dot(source=ref(bb),position=position))
        for y,l,r in spans:
            lo=max(0,l-x0-1)
            hi=min(x1-x0,r-x0+1)
            for yy in range(max(0,y-y0-1),min(y1-y0,y-y0+2)):
                residual[yy][lo:hi]=bytes([background])*(hi-lo)
    if (any(min(row)<background-3 or max(row)>background+3 for row in residual)
            and not clear_jpeg_edge_noise(data,rows,residual,inner,panel,background,outline is not None)):
        return unknown("图形区域含无法归属的像素，可能涉及遮挡。",panel)
    return Mark(source=ref(panel),boundary=ref(box) if outline else None,closed=closed,complete=True,dots=dots,rings=rings,
                basis="已完整检查图形区内可辨的边迹、封闭区域和点状元素。")

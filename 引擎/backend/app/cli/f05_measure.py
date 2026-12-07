"""Observe colour disks and measure ink on framed, front-facing package panels."""
import base64
from collections import Counter
import gzip
import re
import struct

from app.rules.f05_measure import ColourDot, HeightGroup, MeasurePage
from .b001_extract import compact, enclosing_frame, encloses, lines_by_row, normalize, pixels, recognize
from .r008 import clear_panel, jpeg_list_panel_clear
from .r026 import bounds, components, is_disk


def raster(page):
    bmp = gzip.decompress(base64.b64decode(page.pop("raster")))
    w, h, planes, depth = struct.unpack_from("<iiHH", bmp, 18)
    if (w,h,planes,depth) != (page["width"],page["height"],1,24):
        raise ValueError("unexpected OCR raster")
    start = struct.unpack_from("<I",bmp,10)[0]
    stride = (w*3+3) & ~3
    bgr = [bmp[start+y*stride:start+y*stride+w*3] for y in reversed(range(h))]
    rows = [bytes(map(min, row[0::3], row[1::3], row[2::3])) for row in bgr]
    return rows, bgr


def colour_of(b, g, r):
    if b >= 90 and b-max(r,g) >= 55:
        return "blue"
    if min(r,g)>=120 and min(r,g)-b>=60 and abs(r-g)<=65:
        return "yellow"
    if max(r,g,b)-min(r,g,b)<12:
        return "uncertain"
    if max(r,g)-max(min(r,g),b)>=65:
        return "other"
    return "uncertain"


def jpeg_disk_mask(mask,offset_x,offset_y,title):
    # Require the disk contour to survive two contrast thresholds. Preserve
    # other faint marks so they continue to block conclusions about absence.
    strong = list(components(mask, re.compile(rb"[\x00-\xa0]+")))
    moderate = list(components(mask, re.compile(rb"[\x00-\xc8]+")))
    stable = {tuple(bounds(s)) for s in moderate if is_disk(s, bounds(s))}
    left,top,right,bottom=title
    known_blocks={(x,y) for x in range(left//8,(right-1)//8+1)
                        for y in range(top//8,(bottom-1)//8+1)}
    for spans in strong:
        box = bounds(spans)
        if not is_disk(spans, box) or not any(max(abs(a-b) for a,b in zip(box,other))<=2 for other in stable):
            continue
        for y, start, end in spans:
            known_blocks.update(((x+offset_x)//8,(y+offset_y)//8) for x in range(start,end))
            for yy in range(max(0,y-2),min(len(mask),y+3)):
                for x in range(max(0,start-2),min(len(mask[yy]),end+2)):
                    if mask[yy][x]>160:
                        mask[yy][x]=255
    for spans in components(mask,re.compile(rb"[\x00-\xef]+")):
        if sum(end-start for _,start,end in spans)>2:
            continue
        points=[(x,y) for y,start,end in spans for x in range(start,end)]
        if all(mask[y][x]>200 and ((x+offset_x)//8,(y+offset_y)//8) in known_blocks for x,y in points):
            for x,y in points:
                mask[y][x]=255
    return mask


def dot_panel(rows, bgr, frame, title, ref, log, jpeg=False):
    l,t,r,b = frame
    # Every nonwhite component inside the border must be accounted for before
    # using absence. A partial disk touching the inspection edge is unresolved.
    left,top,right,bottom = l+3,t+3,r-3,b-3
    mask = [bytearray(row[left:right]) for row in rows[top:bottom]]
    x0,y0,x1,y1 = title
    for y in range(max(top,y0-2),min(bottom,y1+2)):
        a,end = max(x0-2,left)-left, min(x1+2,right)-left
        mask[y-top][a:end] = b"\xff"*(end-a)
    if jpeg:
        mask=jpeg_disk_mask(mask,left,top,title)
    complete = True
    dots = []
    for spans in components(mask,re.compile(rb"[\x00-\xef]+")):
        bb = bounds(spans)
        box = [bb[0]+left,bb[1]+top,bb[2]+left,bb[3]+top]
        if bb[0]==0 or bb[1]==0 or box[2]==right or box[3]==bottom:
            complete = False
            continue
        if not is_disk(spans,bb):
            complete = False
            continue
        votes = Counter()
        for y,a,end in spans:
            strip = bgr[y+top][3*(a+left):3*(end+left)]
            votes.update(colour_of(blue,green,red) for blue,green,red in zip(strip[::3],strip[1::3],strip[2::3]))
        colour,count = votes.most_common(1)[0]
        if count < .90*votes.total():
            colour = "uncertain"
        dots.append(ColourDot(source=ref(box),colour=colour))
        log.setdefault("colour_votes",[]).append(dict(box=box,votes=dict(votes)))
    return dots,complete


def glyph_boxes(page, rows, line, model):
    """Locate the value suffix in OCR words, then measure actual separated glyph ink."""
    w,h=page["width"],page["height"]
    words=[]
    for item in page["lines"]:
        for word in item["words"]:
            x,y,ww,hh=word["rect"]
            box=[round(x),round(y),round(x+ww),round(y+hh)]
            if encloses(line,box):
                words.append((box,compact(word["text"])))
    suffix=""
    boxes=[]
    for box,text in sorted(words,reverse=True):
        suffix=text+suffix
        boxes.append(box)
        if suffix==model:
            break
        if not model.endswith(suffix):
            return []
    if suffix!=model:
        return []
    l,t=max(0,min(b[0] for b in boxes)-2),max(0,min(b[1] for b in boxes)-2)
    r,b=min(w,max(b[2] for b in boxes)+2),min(h,max(b[3] for b in boxes)+2)
    glyphs=[]
    for span in components([row[l:r] for row in rows[t:b]], re.compile(rb"[\x00-\x7f]+")):
        x0,y0,x1,y1=bounds(span)
        if x0==0 or y0==0 or x1==r-l or y1==b-t:
            return []
        glyphs.append([x0+l,y0+t,x1+l,y1+t])
    glyphs.sort()
    if len(glyphs)!=len(model) or any(a[2]>b[0] for a,b in zip(glyphs,glyphs[1:])):
        return []
    return glyphs


def badge_group(data,material,page,rows,lines,ref,log):
    titles=[box for text,box in lines if text.startswith(("练习","PRACT"))]
    models=[(m[1],box) for text,box in lines
            if (m:=re.fullmatch(r"(?:型号|MODEL)[:：。]?([A-Z0-9]+)",text))]
    if len(titles)!=1 or len(models)!=1:
        return None
    model,model_line=models[0]
    badge=enclosing_frame(rows,titles)
    group=enclosing_frame(rows,[model_line])
    if (not badge or not group or group==badge or not encloses(group,badge)
            or not encloses([2,2,page["width"]-2,page["height"]-2],group)):
        return None
    def panel_clear(frame, regions):
        return clear_panel(rows,frame,regions) or (
            material["media_type"]=="image/jpeg" and jpeg_list_panel_clear(rows,frame,regions))
    if enclosing_frame(rows,[badge])!=group or not panel_clear(group,[badge,model_line]):
        return None
    crop=recognize(data,material,badge)
    log["badge_crop"]=crop["lines"]
    names=[compact(s).upper() for s,_ in lines_by_row(crop)]
    badge_clear=panel_clear(badge,titles)
    if not badge_clear and material["media_type"]=="image/jpeg" and len(names)==1:
        from .annotation_lines import page_box
        from .r026 import clear_jpeg_edge_noise
        l,t,r,b=badge
        boxes=[page_box(box,badge) for _,box in lines_by_row(crop)]
        inner=[l+4,t+4,r-4,b-4]
        residual=[bytearray(line[l+4:r-4]) for line in rows[t+4:b-4]]
        for a,c,z,d in titles+boxes:
            left,right=max(a-2,l+4),min(z+2,r-4)
            for y in range(max(c-2,t+4),min(d+2,b-4)):
                if right>left:
                    residual[y-t-4][left-l-4:right-l-4]=bytes([255])*(right-left)
        badge_clear=clear_jpeg_edge_noise(data,rows,residual,inner,badge,255,True)
    if names not in (["练习标志"],["PRACTICEMARK"]) or not badge_clear:
        return None
    chars=glyph_boxes(page,rows,model_line,model)
    heights={b-t for _,t,_,b in chars}
    if len(heights)!=1:
        return None
    # enclosing_frame returns the inner-most top/bottom rulings. Extend
    # through their full ink thickness to recover the physical badge height.
    l,t,r,b=badge
    while t and max(rows[t-1][l:r])<=168:
        t-=1
    while b<len(rows) and max(rows[b][l:r])<=168:
        b+=1
    log.update(model=model,badge_px=[l,t,r,b],group_px=group,character_px=chars)
    return HeightGroup(source=ref(group),badge=ref([l,t,r,b]),characters=[ref(c) for c in chars],
                       badge_height=b-t,character_height=heights.pop())


def inspect_page(data, material, log):
    source={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows,bgr=raster(page)
    log["ocr"]=page
    if material["role"]!="package_photos":
        return MeasurePage(source=source,basis="未指定为包装照片。")
    w,h=page["width"],page["height"]
    def ref(box):
        return dict(source,bbox=normalize(box,w,h))
    lines=[(compact(s).upper(),pixels(box,w,h)) for s,box in lines_by_row(page)]
    panels=[box for s,box in lines if s in {"包装标识区","标识区","PACKAGEMARKS","MARKINGAREA"}]
    panel=None
    dots=[]
    complete=colour=False
    if len(panels)==1:
        panel=enclosing_frame(rows,panels)
        if panel and encloses([2,2,w-2,h-2],panel):
            dots,complete=dot_panel(rows,bgr,panel,panels[0],ref,log,material["media_type"]=="image/jpeg")
            # A short contiguous run excludes isolated colour noise on gray scans.
            colour=any(re.search(b"\\x01{8,}",bytes(max(b,g,r)-min(b,g,r)>=45 for b,g,r in
                           zip(row[::3],row[1::3],row[2::3])))
                       for row in bgr if row[::3]!=row[1::3] or row[::3]!=row[2::3])
    group=badge_group(data,material,page,rows,lines,ref,log)
    basis = ("已确认标志、同组型号及字符像素高度。" if group else
             "有边界的包装标识区已完整检查。" if complete else "未能完整确认标识区或同组标志和型号。")
    return MeasurePage(source=source,panel=ref(panel) if panel else None,dots=dots,
                       colour_visible=colour,panel_complete=complete,group=group,basis=basis)

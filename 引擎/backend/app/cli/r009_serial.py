"""Bind a readable serial field to the item identifier printed on the same surface."""
import hashlib
import re
from collections import Counter, defaultdict

from app.rules.r009 import SerialPage
from .b001_extract import compact, encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .b001_surface import _ruled_layers
from .f02_card import SYMBOLS, read_symbols, scores
from .r014 import matches_glyph
from .r035 import opaque_patch
from .r041 import glyphs
from .r050 import ink_box, runs


ITEM = re.compile(r"(商品|产品|实物|单品|物件|ITEM|PRODUCT)(?:编号|第|[:#-])?"
                  r"([甲乙丙丁戊己庚辛壬癸]|[一二三四五六七八九十]+|[0-9]{1,5}|[A-Z](?:-?[0-9]{1,5})?)号?",re.I)
SERIAL = re.compile(r"(?:序列号|SERIALNUMBER|SERIALNO\.?|S/N)[:.．。·]?(.*)",re.I)
EXCLUDED = re.compile(r"说明书|说明卡|附件清单|序列号示例|序列号样例|设计稿|渲染图|样板")


def word_groups(page):
    """Keep independent captions distinct even when OCR gives them one baseline."""
    for line in page["lines"]:
        group = []
        for word in sorted(line["words"],key=lambda w:w["rect"][0]):
            x,y,w,h = word["rect"]
            if group and x-group[-1]["rect"][0]-group[-1]["rect"][2]>1.5*h:
                yield group
                group = []
            group.append(word)
        if group:
            yield group


def group_box(group):
    rects = [w["rect"] for w in group]
    return [min(x for x,y,w,h in rects),min(y for x,y,w,h in rects),
            max(x+w for x,y,w,h in rects),max(y+h for x,y,w,h in rects)]


def item_reading(raw):
    text = compact(raw)
    match = ITEM.fullmatch(text.removeprefix("独立"))
    if match:
        return match[0]
    return text if text in {"商品本体","产品本体","实物本体","商品实物","产品实物"} else None


def crop_box(box, bounds, pad):
    return [max(bounds[0],box[0]-pad),max(bounds[1],box[1]-pad),
            min(bounds[2],box[2]+pad),min(bounds[3],box[3]+pad)]


def closed(rows,layer):
    (l,t,r,b),thickness,edge,_ = layer
    stripe = bytes([edge])*thickness
    return all(row[l:l+thickness]==stripe and row[r-thickness:r]==stripe for row in rows[t:b])


def supporting_fill(rows,anchor):
    """Follow the connected stock around a text line, independent of the object's outline."""
    l,t,r,b=anchor
    shade=Counter(b"".join(row[l:r] for row in rows[t:b])).most_common(1)
    if not shade or shade[0][0]<150:
        return None
    shade=shade[0][0]
    pattern=re.compile(re.escape(bytes([shade]))+b"+")
    bands={}
    def spans(y):
        if y not in bands:
            bands[y]=[m.span() for m in pattern.finditer(rows[y])]
        return bands[y]
    seed=max(((min(z,r)-max(a,l),y,a,z) for y in range(t,b) for a,z in spans(y)
              if a<r and l<z),default=None)
    if seed is None:
        return None
    pending=[seed[1:]]
    seen=set(pending)
    region=defaultdict(list)
    while pending:
        y,a,z=pending.pop()
        # A fill open to the photograph boundary provides no closed owner.
        if a==0 or z==len(rows[0]) or y in (0,len(rows)-1) or len(seen)>60000:
            return None
        region[y].append((a,z))
        for yy in (y-1,y+1):
            for left,right in spans(yy):
                segment=(yy,left,right)
                if left<z and a<right and segment not in seen:
                    seen.add(segment)
                    pending.append(segment)
    box=[min(a for _,a,_ in seen),min(region),max(z for _,_,z in seen),max(region)+1]
    return box,shade,region


def on_fill(surface,box):
    if not encloses(surface[0],box):
        return False
    l,t,r,b=box
    def coverage(l,t,r,b):
        shared=sum(max(0,min(z,r)-max(a,l)) for y in range(t,b) for a,z in surface[2].get(y,()))
        return shared/((r-l)*(b-t))
    pad=max(3,(b-t)//4)
    return coverage(l,t,r,b)>.15 and coverage(*crop_box(box,surface[0],pad))>.4


def nearby_item(data,material,rows,title,surface):
    """Reread unrecognised ink lines next to a body legend, on that same surface."""
    l,t,r,b=title
    h=b-t
    zone=[max(surface[0][0],l-h),max(surface[0][1],t-3*h),
          min(surface[0][2],r+2*h),min(surface[0][3],b+4*h)]
    x,y,right,bottom=zone
    out=[]
    for a,z in runs(min(row[x:right])<145 for row in rows[y:bottom]):
        box=ink_box(rows,[x,y+a,right,y+z])
        if not box or z-a<h*.45 or z-a>h*2 or min(box[3],b)-max(box[1],t)>.4*h:
            continue
        if not on_fill(surface,box):
            continue
        roi=crop_box(box,surface[0],max(6,(z-a)//2))
        for scale in (1,2):
            values=[item_reading(s) for s,_ in lines_by_row(recognize(data,material,roi,scale=scale))]
            if len(values)==1 and values[0] and ITEM.fullmatch(values[0]):
                out.append((values[0],box))
                break
    return out


def fastened_plate(body,plate,field):
    """Check surrounding body stock and paired small mounting marks inside the plate."""
    l,t,r,b=plate[0]
    if not encloses(body[0],plate[0]):
        return False
    margin=max(7,(field[3]-field[1])//2)
    points=[((l+r)//2,t-margin),((l+r)//2,b+margin),(l-margin,(t+b)//2),(r+margin,(t+b)//2)]
    if not all(any(a<=x<z for a,z in body[2].get(y,())) for x,y in points):
        return False
    max_size=max(5,(field[3]-field[1])//2)
    count=0
    for y in range(t,b):
        spans=sorted(plate[2][y])
        gaps=[(u[1],v[0]) for u,v in zip(spans,spans[1:]) if 2<=v[0]-u[1]<=max_size]
        paired=(y<field[1]-max_size or y>field[3]+max_size) and any(
            a-l<(r-l)/6 and r-z<(r-l)/6 and abs((q-a)-(z-s))<=2
            for a,q in gaps for s,z in gaps if q<s)
        count=count+1 if paired else 0
        if count>=3:
            return True
    return False


def separate_letters(rows,boxes,count):
    """Split adjoining ink columns only where the two printed letters are disconnected."""
    if not boxes or not len(boxes)<count<=64:
        return boxes
    separated=[]
    for l,t,r,b in boxes:
        if r-l<=b-t or (r-l)*(b-t)>12000:
            separated.append((l,t,r,b))
            continue
        ink={(x,y) for y in range(t,b) for x in range(l,r) if rows[y][x]<145}
        components=[]
        while ink:
            first=ink.pop()
            stack=[first]
            xs,ys=[first[0]],[first[1]]
            while stack:
                x,y=stack.pop()
                for a in (x-1,x,x+1):
                    for z in (y-1,y,y+1):
                        if (a,z) in ink:
                            ink.remove((a,z))
                            stack.append((a,z))
                            xs.append(a)
                            ys.append(z)
            components.append((min(xs),min(ys),max(xs)+1,max(ys)+1))
        components.sort()
        if (len(components)>1 and all(v[3]-v[1]>(b-t)*.55 for v in components)
                and all(u[2]<=v[0] for u,v in zip(components,components[1:]))):
            separated.extend(components)
        else:
            separated.append((l,t,r,b))
    return separated if len(separated)==count else boxes


def inspect_serial(data, material, log, *, page_rows=None):
    if material["role"] not in {"product_photos","package_photos"}:
        return None
    if page_rows is None:
        page = log.get("ocr")
        if not page or "raster" not in page:
            page = recognize(data,material)
        rows = pixel_rows(page)
    else:
        page,rows = page_rows
    log["ocr"] = page
    w,h = page["width"],page["height"]
    if any(EXCLUDED.search(compact(line["text"])) for line in page["lines"]):
        return None
    items = [(item,group_box(group)) for group in word_groups(page)
             if (item:=item_reading("".join(word["text"] for word in group)))]
    serials = [(m[1],pixels(box,w,h)) for raw,box in lines_by_row(page)
               if (m:=SERIAL.fullmatch(compact(raw)))]
    numbered=[v for v in items if ITEM.fullmatch(v[0])]
    body_titles=[v for v in items if not ITEM.fullmatch(v[0])]
    if len(numbered)>1 or len(body_titles)>1 or not items or len(serials)!=1:
        return None
    if not numbered and body_titles and material["role"]=="product_photos":
        legend=body_titles[0][1]
        surface=supporting_fill(rows,legend)
        if surface:
            numbered=nearby_item(data,material,rows,legend,surface)
            if len(numbered)>1:
                return None
    item,header = (numbered or body_titles)[0]
    printed_item = item if ITEM.fullmatch(item) else None
    if printed_item is None and material["role"]!="product_photos":
        return None
    primary,field = serials[0]
    layers = _ruled_layers(rows)
    owners = [z for z in layers if encloses(z[0],header) and encloses(z[0],field)]
    field_fill=None
    if len(owners)==1 and closed(rows,owners[0]):
        outer,edge,_,_ = owners[0]
        if any(not encloses(outer,box) for _,box in body_titles):
            return None
        nested = [z for z in layers if z!=owners[0] and encloses(outer,z[0]) and encloses(z[0],field)]
        if len(nested)>1 or (nested and (encloses(nested[0][0],header) or not closed(rows,nested[0]))):
            return None
        (l,t,r,b),stroke,_,paper = nested[0] if nested else owners[0]
        inner = [l+stroke,t+stroke,r-stroke,b-stroke]
        bounds = [outer[0]+edge,outer[1]+edge,outer[2]-edge,outer[3]-edge]
        extras=[z[0] for z in layers if z!=owners[0] and z not in nested and encloses(outer,z[0])]
    else:
        if material["role"]!="product_photos" or not body_titles:
            return None
        body=supporting_fill(rows,header)
        if not body or not on_fill(body,header) or not on_fill(body,body_titles[0][1]):
            return None
        direct=on_fill(body,field)
        plate=body if direct else supporting_fill(rows,field)
        if not plate or not on_fill(plate,field) or (not direct and not fastened_plate(body,plate,field)):
            return None
        outer=bounds=body[0]
        inner,paper=plate[:2]
        field_fill=plate[2]
        extras=[z[0] for z in layers if encloses(inner,z[0]) and z[0]!=inner]
        log["serial_surface"]=dict(body_px=outer,field_surface_px=inner,direct_print=direct)
    def confirm_item():
        for padding,scale in ((1,1),(.5,1),(1,2)):
            roi = crop_box(header,bounds,max(6,round((header[3]-header[1])*padding)))
            if [item_reading(raw) for raw,_ in lines_by_row(recognize(data,material,roi,scale=scale))]==[item]:
                return True
        return False
    if not confirm_item():
        return None
    src = {k:material[k] for k in ("material_id","page_index")}
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    regions = [ref(header),ref(outer),ref(inner)]
    def fact(basis,value=None,blank=False):
        log["serial_field"] = dict(item=item,header=header,field_scope=inner,value=value,blank=blank,basis=basis)
        visual = hashlib.sha256(w.to_bytes(4,"big")+h.to_bytes(4,"big")+b"".join(rows)).hexdigest()
        # Direct printing can give the body and the field the same supporting region.
        distinct_regions = {tuple(region["bbox"]): region for region in regions}
        return SerialPage(source=src,regions=list(distinct_regions.values()),kind="numbered_product" if printed_item else "unkeyed_product",item=printed_item,
                            complete=value is not None or blank,blank=blank,value=value,
                            pixels_sha256=visual,sha256=log.get("sha256") or hashlib.sha256(data).hexdigest(),basis=basis)
    if extras:
        regions.extend(ref(overlay) for overlay in extras)
        return fact(f"{item}的记录区域另有独立框或遮挡，字段归属或值区未能确认。")
    # On a contoured body the outer rim or a dial can cross the text baseline.
    # Search around the observed field and make sure its ink terminates inside.
    search = crop_box(field,inner,max(10,field[3]-field[1])) if field_fill else inner
    x0,y0,x1,y1 = search
    bands = runs(min(row[x0:x1])<145 for row in rows[y0:y1])
    candidates = []
    for a,z in bands:
        rect = ink_box(rows,[x0,y0+a,x1,y0+z])
        if (rect and min(rect[2],field[2])>max(rect[0],field[0])
                and abs((rect[1]+rect[3]-field[1]-field[3])/2)<max(z-a,field[3]-field[1])):
            candidates.append(rect)
    if len(candidates)!=1 or (field_fill and (candidates[0][0]<=x0 or candidates[0][2]>=x1)):
        return fact(f"{item}的序列号行未能唯一定位。")
    box = candidates[0]
    regions.append(ref(box))
    band = [row[x0:x1].replace(bytes([paper]),b"\xff") for row in rows[box[1]:box[3]]]
    if opaque_patch(band,[0,0,x1-x0,len(band)]):
        return fact(f"{item}的序列号行存在遮挡。")
    roi = crop_box(box,inner,max(6,(box[3]-box[1])//2))
    parts = glyphs(rows,[box[0]-4,box[1]-4,box[2]+4,box[3]+4])
    colons = [i for i,((a,y,z,bottom),dots) in enumerate(parts) if i>0 and len(dots)==2
              and z-a < .45*(bottom-y) and all(e-s<=1.7*(z-a) for s,e in dots)]
    if len(colons)!=1:
        return fact(f"{item}的序列号字段和值区边界未能确认。")
    end = parts[colons[0]][0][2]
    tail = [part for part,_ in parts[colons[0]+1:]]
    tail = separate_letters(rows,tail,len(primary))
    reads=[primary]
    key_confirmed=False
    def verified(candidate):
        value=next((text for previous in reads
                    if (text:=read_symbols(rows,tail,[previous,candidate],serial=True))),None)
        reads.append(candidate)
        if value and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",value):
            regions.append(ref([tail[0][0],box[1],tail[-1][2],box[3]]))
            return fact(f"{item}与序列号字段属于同一物件区域，原位复读并逐字形核实序列号 {value}。",value)
    for scale in (1,2):
        repeat = [SERIAL.fullmatch(compact(s)) for s,_ in lines_by_row(recognize(data,material,roi,scale=scale))]
        if len(repeat)!=1 or not repeat[0]:
            continue
        key_confirmed=True
        if not tail and not primary and not repeat[0][1]:
            limit=(min(max((z for _,z in field_fill[y]),default=end) for y in range(box[1],box[3]))
                   if field_fill else inner[2])
            # The first pixel after a thresholded colon may retain its faint edge.
            if limit-end>2*(box[3]-box[1]) and all(abs(row[end]-paper)<=2 and
                    not row[end+1:limit].strip(bytes([paper])) for row in rows[box[1]:box[3]]):
                regions.append(ref([end,box[1],limit,box[3]]))
                return fact(f"{item}的序列号字段名及终止冒号已核实，完整值区为空。",blank=True)
        result=verified(repeat[0][1])
        if result:
            return result
    if key_confirmed and tail:
        value_box=[tail[0][0],box[1],tail[-1][2],box[3]]
        value_roi=crop_box(value_box,inner,max(5,(box[3]-box[1])//2))
        value_roi[0]=max(value_roi[0],end+1)
        for scale in (1,2):
            standalone=[compact(s) for s,_ in lines_by_row(recognize(data,material,value_roi,scale=scale))]
            if len(standalone)==1:
                result=verified(standalone[0])
                if result:
                    return result
        # Resolve a single non-ASCII OCR candidate only if the actual glyph
        # decisively matches a Latin letter/digit over the observed symbol itself.
        if len(set(reads))==1 and len(primary)==len(tail) and len(reads)>=3:
            uncertain=[i for i,c in enumerate(primary) if not c.isascii()]
            if len(uncertain)==1:
                i=uncertain[0]
                ranking=scores(rows,tail[i])
                best=min(ranking,key=lambda c:min(ranking[c]))
                if best.isascii() and best.isalnum() and matches_glyph(rows,tail[i],best,SYMBOLS+primary[i],.12):
                    corrected=primary[:i]+best+primary[i+1:]
                    if read_symbols(rows,tail,[corrected],serial=True)==corrected:
                        regions.append(ref(value_box))
                        return fact(f"{item}的序列号 {corrected} 已逐字形比对，歧义位置已与原 OCR 字符的字模区分。",corrected)
    return fact(f"{item}已定位，序列号字符未能完整核实。")

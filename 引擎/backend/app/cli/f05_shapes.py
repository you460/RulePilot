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


def flat_square(spans,box):
    if square(spans,box):
        return True
    # The four extreme corners may land on half-covered raster pixels.
    l,t,r,b=box
    if abs((r-l)-(b-t))>2 or min(r-l,b-t)<16:
        return False
    adjusted=[]
    middle=[(a,z) for y,a,z in spans if y==(t+b)//2]
    for y,a,z in spans:
        if y in (t,b-1) and a<=l+1 and z>=r-1:
            a,z=l,r
        if len(middle)==2:
            left_end,right_start=middle[0][1],middle[1][0]
            if a==l and abs(z-left_end)<=1:
                z=left_end
            if z==r and abs(a-right_start)<=1:
                a=right_start
        adjusted.append((y,a,z))
    return rectangular_outline(adjusted,box)


def _jpeg_square(spans, box):
    if flat_square(spans, box):
        return True
    l, t, r, b = box
    w, h = r - l, b - t
    if min(w, h) < 16 or abs(w - h) > max(3, int(0.05 * w)):
        return False
    area = sum(z - a for _, a, z in spans)
    if area >= 0.95 * w * h:
        return True
    by_y = {}
    for y, a, z in spans:
        by_y.setdefault(y, []).append((a, z))
    if len(by_y) < h - 2:
        return False
    top_ok = any(sum(z - a for a, z in by_y.get(yy, ())) >= 0.92 * w for yy in range(t, min(b, t + 4)))
    bot_ok = any(sum(z - a for a, z in by_y.get(yy, ())) >= 0.92 * w for yy in range(max(t, b - 4), b))
    if not (top_ok and bot_ok):
        return False
    mid_rows = [by_y[y] for y in range(t + h // 4, b - h // 4) if y in by_y]
    if not mid_rows:
        return False
    two_sided = sum(len(parts) == 2 and parts[0][0] <= l + 2 and parts[-1][1] >= r - 2 for parts in mid_rows)
    if two_sided < 0.90 * len(mid_rows):
        return False
    lefts = [parts[0][1] for parts in mid_rows if len(parts) == 2]
    rights = [parts[1][0] for parts in mid_rows if len(parts) == 2]
    return max(lefts) - min(lefts) <= 3 and max(rights) - min(rights) <= 3


def _jpeg_ring(spans, box):
    if is_ring(spans, box):
        return True
    by_y = {}
    for y, a, z in spans:
        by_y.setdefault(y, []).append((a, z))
    silhouette = [(y, parts[0][0], parts[-1][1]) for y, parts in sorted(by_y.items())]
    hole = [(y, parts[0][1], parts[-1][0]) for y, parts in sorted(by_y.items()) if len(parts) >= 2 and parts[-1][0] > parts[0][1]]
    if not hole or not is_disk(silhouette, box):
        return False
    inner = bounds(hole)
    l, t, r, b = box
    return (abs(inner[0] + inner[2] - l - r) <= 4 and abs(inner[1] + inner[3] - t - b) <= 4
            and is_disk(hole, inner))


def flat_front_jpeg(rows, lines, ref, log):
    """JPEG-tolerant counterpart of flat_front: single two-tone planar face with printed ring+square field."""
    from collections import Counter
    from statistics import median
    from .f04_geometry import single_flat_face
    if not lines or any(re.search(r"说明|附件|附页|背面|侧面|作废|INSERT|CARD|BACK|SIDE|VOID", s) for s, _ in lines):
        return
    face = single_flat_face(rows, jpeg=True)
    if not face:
        return
    l, t, r, b = face
    x0, y0, x1, y1 = l + 6, t + 6, r - 6, b - 6
    if x1 - x0 < 80 or y1 - y0 < 80:
        return
    top = rows[y0][x0:x1]
    side = bytes(row[x0] for row in rows[y0:y1])
    if max(top) - min(top) > 50 and max(side) - min(side) <= 16:
        profile, vertical = top, True
        if any(abs(a - z) > 16 for a, z in zip(top, rows[y1 - 1][x0:x1])):
            return
    elif max(side) - min(side) > 50 and max(top) - min(top) <= 16:
        profile, vertical = side, False
        if any(abs(a - z) > 16 for a, z in zip(side, bytes(row[x1 - 1] for row in rows[y0:y1]))):
            return
    else:
        return
    p0, p1 = round(median(profile[:16])), round(median(profile[-16:]))
    dark, stock = sorted((p0, p1))
    if stock - dark < 50:
        return
    stock_indices = [i for i, v in enumerate(profile) if abs(v - stock) <= 12]
    dark_indices = [i for i, v in enumerate(profile) if abs(v - dark) <= 12]
    if not stock_indices or not dark_indices:
        return
    if len(profile) - len(stock_indices) - len(dark_indices) > 16:
        return
    a, z = stock_indices[0] + 4, stock_indices[-1] - 3
    L, T, R, B = (x0 + a, y0, x0 + z, y1) if vertical else (x0, y0 + a, x1, y0 + z)
    if R - L < 50 or B - T < 50:
        return
    body = [row[L:R] for row in rows[T:B]]
    cutoff = (dark + stock) // 2
    # Detect ring and square shapes in the stock region directly via dark threshold.
    table = bytes(int(i <= cutoff) for i in range(256))
    shapes = []
    for spans in components([row.translate(table) for row in body], DARK):
        bb = bounds(spans)
        rect = [L + bb[0], T + bb[1], L + bb[2], T + bb[3]]
        if min(bb[2] - bb[0], bb[3] - bb[1]) < 16:
            continue
        kind = "ring" if _jpeg_ring(spans, bb) else "square" if _jpeg_square(spans, bb) else None
        if kind:
            inside_word = any(
                len(text) >= 3 and re.fullmatch(r"[A-Z一-鿿]+", text)
                and encloses([i - 4, j - 4, k + 4, m + 4], rect) and (k - i) > 2 * (bb[2] - bb[0])
                for text, (i, j, k, m) in lines
            )
            if not inside_word:
                shapes.append((kind, rect))
        else:
            if not any(encloses([i - 8, j - 8, k + 8, m + 8], rect) for _, (i, j, k, m) in lines):
                return
    if sorted(k for k, _ in shapes) != ["ring", "square"]:
        return
    # Require a readable caption outside the two shapes.
    caption = any(len(text) >= 2 and re.search(r"[A-Z一-鿿]", text) for text, _ in lines)
    if not caption:
        return
    sbox = [min(s[0] for _, s in shapes), min(s[1] for _, s in shapes),
            max(s[2] for _, s in shapes), max(s[3] for _, s in shapes)]
    log.update(frame_px=[l, t, r, b], printed_field_px=sbox, shape_boxes_px=dict(shapes))
    return ShapePage(source=ref([l, t, r, b]), face="package", complete=False,
                     icons=[Icon(kind=k, source=ref(bb)) for k, bb in shapes],
                     basis="标准正视图声明与单个完整平面一致，同一印刷区内定位到唯一圆环和方标。")


def flat_front(rows, lines, ref, log):
    """Resolve only a single two-tone planar face with a flat printed icon field."""
    from collections import Counter
    if not lines or any(re.search(r"说明|附件|附页|背面|侧面|作废|INSERT|CARD|BACK|SIDE|VOID", s) for s, _ in lines):
        return
    bg = bytes([rows[0][0]])
    extents = [(y, len(row)-len(row.lstrip(bg)), len(row.rstrip(bg)))
               for y,row in enumerate(rows) if row.strip(bg)]
    if not extents:
        return
    t,l,r = extents[0]
    b = extents[-1][0]+1
    if (min(l,t,len(rows)-b,len(rows[0])-r)<2 or min(r-l,b-t)<80
            or len(extents)!=b-t or any((a,z)!=(l,r) for _,a,z in extents[1:-1])):
        return
    # The outer stock must have exactly one straight, full-length colour break.
    x0,y0,x1,y1 = l+3,t+3,r-3,b-3
    top = rows[y0][x0:x1]
    side = bytes(row[x0] for row in rows[y0:y1])
    if len(set(top))>1 and len(set(side))==1:
        profile, vertical = top, True
        if rows[y1-1][x0:x1]!=top:
            return
    elif len(set(side))>1 and len(set(top))==1:
        profile, vertical = side, False
        if bytes(row[x1-1] for row in rows[y0:y1])!=side:
            return
    else:
        return
    dark, stock = sorted((profile[0],profile[-1]))
    if stock-dark<50:
        return
    stock_indices = [i for i,v in enumerate(profile) if v==stock]
    dark_indices = [i for i,v in enumerate(profile) if v==dark]
    if any(v[-1]-v[0]+1!=len(v) for v in (stock_indices,dark_indices)) or len(profile)-len(stock_indices)-len(dark_indices)>2:
        return
    a,z = stock_indices[0]+2,stock_indices[-1]-1
    L,T,R,B = (x0+a,y0,x0+z,y1) if vertical else (x0,y0+a,x1,y0+z)
    if R<=L or B<=T:
        return
    body=[row[L:R] for row in rows[T:B]]
    counts=Counter(b"".join(body))
    shades=[v for v,c in counts.most_common() if v not in (stock,dark) and abs(v-stock)>=3 and v>dark+40]
    if not shades:
        return
    tint=bytes([shades[0]])
    runs=[(y,row.find(tint*12),row.rfind(tint*12)+12) for y,row in enumerate(body) if tint*12 in row]
    if not runs:
        return
    p,q=min(i for _,i,_ in runs),max(j for _,_,j in runs)
    u,v=runs[0][0],runs[-1][0]+1
    if min(p,u,R-L-q,B-T-v)<4 or q-p<35 or v-u<35:
        return
    # Field edge, including its one-pixel antialias fringe, meets bare stock.
    stock_byte=bytes([stock])
    if any(row[p-2:q+2].strip(stock_byte) for row in (body[u-2],body[v+1])) or any(
            row[p-2]!=stock or row[q+1]!=stock for row in body[u:v]):
        return
    if any(row[p:q].strip(tint) for row in (body[u],body[v-1])) or any(
            row[p]!=tint[0] or row[q-1]!=tint[0] for row in body[u:v]):
        return
    box=[L+p,T+u,L+q,T+v]
    shapes=[]
    cutoff=(dark+tint[0])//2
    table=bytes(int(i<=cutoff) for i in range(256))
    field=[row[p:q].translate(table) for row in body[u:v]]
    for spans in components(field,DARK):
        bb=bounds(spans)
        kind="ring" if is_ring(spans,bb) else "square" if flat_square(spans,bb) else None
        if not kind or min(bb[0],bb[1],q-p-bb[2],v-u-bb[3])<3 or min(bb[2]-bb[0],bb[3]-bb[1])<16:
            return
        shapes.append((kind,[bb[0]+box[0],bb[1]+box[1],bb[2]+box[0],bb[3]+box[1]]))
    # Blended pixels must border actual dark ink; a separate pale overlay is unresolved.
    for y,row in enumerate(body[u:v]):
        for x,shade in enumerate(row[p:q]):
            if shade!=tint[0] and not any(1 in scan[max(0,x-1):x+2] for scan in field[max(0,y-1):y+2]):
                return
    if sorted(k for k,_ in shapes)!=["ring","square"]:
        return
    # Unexplained pale edges on the stock can belong to an inset card or another face.
    residual=re.compile(b"[^"+re.escape(stock_byte)+b"]+")
    for y,row in enumerate(body):
        for match in residual.finditer(row):
            i,j=match.span()
            if u-1<=y<=v and i>=p-1 and j<=q+1:
                continue
            if not any(a-4<=L+i and L+j<=c+4 and b0-4<=T+y<d+4
                       for _,(a,b0,c,d) in lines):
                return
    # Outside the field, substantial ink must be caption text, never a competing icon.
    caption=False
    for is_stock,indices in ((True,stock_indices),(False,dark_indices)):
        a,z=indices[0]+2,indices[-1]-1
        X,Y,Z,H=(x0+a,y0,x0+z,y1) if vertical else (x0,y0+a,x1,y0+z)
        threshold=bytes(int((i<=cutoff) if is_stock else (i>cutoff)) for i in range(256))
        for spans in components([row[X:Z].translate(threshold) for row in rows[Y:H]],DARK):
            bb=bounds(spans)
            rect=[X+bb[0],Y+bb[1],X+bb[2],Y+bb[3]]
            if is_stock and encloses(box,rect):
                continue
            if min(bb[2]-bb[0],bb[3]-bb[1])>=16 and (flat_square(spans,bb) or is_ring(spans,bb) or is_disk(spans,bb)):
                inside_word=any(len(text)>=3 and re.fullmatch(r"[A-Z一-鿿]+",text)
                                and encloses([i-2,j-2,k+2,m+2],rect) and (k-i)>2*(bb[2]-bb[0])
                                and (bb[3]-bb[1])<0.45*min(sh[3]-sh[1] for _,sh in shapes)
                                for text,(i,j,k,m) in lines)
                if not inside_word:
                    return
            if is_stock:
                if not any(encloses([i-5,j-5,k+5,m+5],rect) for _,(i,j,k,m) in lines):
                    return
                caption=True
    for text,bb in lines:
        if not intersection(bb,box) and len(text)>=2 and re.search(r"[A-Z一-鿿]",text):
            caption=True
    if not caption:
        return
    log.update(frame_px=[l,t,r,b],printed_field_px=box,shape_boxes_px=dict(shapes))
    return ShapePage(source=ref([l,t,r,b]),face="package",complete=False,
                     icons=[Icon(kind=k,source=ref(bb)) for k,bb in shapes],
                     basis="标准正视图声明与单个完整平面一致，同一印刷区内定位到唯一圆环和方标。")



def inspect_page(data,material,log, *, select_front=False, contexts=None):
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
    if select_front and len(titles) == 2 and {TITLES[text] for text, _ in titles} == {"front", "back"}:
        front, back = sorted(titles, key=lambda item: TITLES[item[0]] != "front")
        front_frame = enclosing_frame(rows, [front[1]])
        back_frame = enclosing_frame(rows, [back[1]])
        if not front_frame or not back_frame or intersection(front_frame, back_frame):
            return unknown("正、背面标题未绑定到两个分离的闭合边框。")
        if min(back_frame[:2]) < 1 or back_frame[2] >= w or back_frame[3] >= h:
            return unknown("背面边界不完整，不能可靠隔离两个视图。")
        log["separate_view_frames_px"] = {"front": front_frame, "back": back_frame}
        titles = [front]
    ctx = contexts.get(material["material_id"]) if isinstance(contexts,dict) else None
    if (select_front and not titles and isinstance(ctx,dict) and ctx.get("face_id")=="front"
            and ctx.get("source_type")=="photo" and ctx.get("is_standard_front_view") is True):
        flat = flat_front(rows,lines,ref,log)
        if flat is None and material["media_type"]=="image/jpeg":
            flat = flat_front_jpeg(rows,lines,ref,log)
        if flat is not None:
            return flat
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


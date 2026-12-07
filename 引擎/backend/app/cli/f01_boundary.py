"""Inspect outlined flat package faces and connections within a single image."""
from collections import Counter
import re

from app.rules.f01_boundary import Scene
from .b001_extract import compact, connection_profile, enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r021 import clear_face
from .r035 import opaque_patch


FACE_NAMES = {"正面":"front", "背面":"back", "左面":"left", "右面":"right", "顶面":"top", "底面":"bottom", "侧面":"side"}
FACE_CAPTION = re.compile(r"(?:外包装|包装资料|包装)/?(正面|背面|左面|右面|顶面|底面|侧面)")
PRODUCT_KEY = re.compile(r"^(产品型号|规格型号|型号|材料编号|产品编号|货号)(?![\u3400-\u9fff])")
FOREIGN_SOURCE = re.compile(r"说明书|说明卡|随箱|附件|附签|质检记录|宣传单|渲染图|设计稿|示意图")
DARK = bytes(int(v<168) for v in range(256))


def ink_bands(rows, box, shade):
    left,top,right,bottom = box
    groups = []
    for y in range(top,bottom):
        row = rows[y][left:right]
        if not row.strip(shade):
            continue
        a, z = right-len(row.lstrip(shade)), left+len(row.rstrip(shade))
        if not groups or y != groups[-1][-1][0]+1:
            groups.append([])
        groups[-1].append((y,a,z))
    return groups


def band_box(group):
    return [min(a for _,a,_ in group),group[0][0],max(z for _,_,z in group),group[-1][0]+1]


def inset_interior(rows, group):
    y,x,end = group[0]
    border = rows[y][x:x+1]
    if border[0]>=168 or end-x<8 or rows[y][x:end].strip(border) or rows[group[-1][0]][x:end].strip(border):
        return None
    interior = []
    for line,a,z in group:
        row = rows[line][x:end]
        if (a,z)!=(x,end) or row[:1]!=border or row[-1:]!=border:
            return None
        if row.strip(border):
            interior.append((line, end-len(row.lstrip(border)), x+len(row.rstrip(border))))
    if not interior:
        return None
    top,left,right = interior[0]
    bottom = interior[-1][0]+1
    shade = rows[top][left:left+1]
    if (bottom-top != len(interior) or any((a,z)!=(left,right) for _,a,z in interior)
            or shade[0]<170 or rows[top][left:right].strip(shade) or rows[bottom-1][left:right].strip(shade)):
        return None
    return [left,top,right,bottom], shade


def inspect_label(data, material, rows, inside, shade, lines, title_height, groups=None):
    """Separate an unobstructed surface from a fully accounted-for label."""
    if groups is None:
        groups = ink_bands(rows,inside,shade)
    boxes = [band_box(group) for group in groups]
    only_print = True
    for l,t,r,b in boxes:
        strip = rows[t:b]
        ink = [row[l:r].replace(shade,b"\xff") for row in strip]
        if opaque_patch(ink,[0,0,r-l,b-t]):
            return False,False,False
        occupied = bytes(any(row[x]!=shade[0] for row in strip) for x in range(l,r))
        if b-t>2.5*title_height or len(re.findall(b"\x01+",occupied))<2:
            only_print = False
    if len(lines)!=len(boxes):
        return True,only_print,False
    for i,((raw,guess),box) in enumerate(zip(lines,boxes)):
        key = PRODUCT_KEY.match(compact(raw))
        pad = max(6,box[3]-box[1])
        if not key or max(abs(a-z) for a,z in zip(guess,box))>2*pad:
            return True,only_print,False
        upper = (groups[i-1][-1][0]+1+box[1])//2 if i else inside[1]
        lower = (box[3]+groups[i+1][0][0])//2 if i+1<len(groups) else inside[3]
        crop = [max(inside[0],box[0]-pad),max(upper,box[1]-pad),
                min(inside[2],box[2]+pad),min(lower,box[3]+pad)]
        secondary = [compact(s) for s,_ in lines_by_row(recognize(data,material,crop,scale=1))]
        if any(FOREIGN_SOURCE.search(s) or FACE_CAPTION.search(s) for s in secondary):
            return False,False,False
        if len(secondary)!=1 or not (local_key := PRODUCT_KEY.match(secondary[0])) or local_key[1]!=key[1]:
            return True,only_print,False
    return True,only_print,True


def smooth_background(rows, frame, *, jpeg=False):
    """Check the visible exterior for additional objects, allowing gradual shading."""
    l,t,r,b = frame
    pad = 4 if jpeg else 0
    step = 16 if jpeg else 4
    w, h = len(rows[0]), len(rows)
    for left,top,right,bottom in ((0,0,w,max(0,t-pad)),(0,min(h,b+pad),w,h),
                                  (0,t,max(0,l-pad),b),(min(w,r+pad),t,w,b)):
        if right<=left or bottom<=top:
            continue
        previous = None
        for y in range(top,bottom):
            strip = rows[y][left:right]
            if strip == previous:
                continue
            flat = not strip.strip(strip[:1])
            if not flat and any(abs(a-z)>step for a,z in zip(strip,strip[1:])):
                return False
            if previous is not None:
                if flat:
                    if max(previous)>strip[0]+step or min(previous)<strip[0]-step:
                        return False
                elif any(abs(a-z)>step for a,z in zip(previous,strip)):
                    return False
            previous = strip
    return True


def border_box(rows, heading):
    """Propose the enclosing dark outline independently of the background colour."""
    dark = [row.translate(DARK) for row in rows]
    marks = [(y,row.find(b"\x01"),row.rfind(b"\x01")+1) for y,row in enumerate(dark) if b"\x01" in row]
    if not marks:
        return None
    left,top = min(a for _,a,_ in marks),marks[0][0]
    right,bottom = max(z for _,_,z in marks),marks[-1][0]+1
    # A closed outline surrounding the title also works with other objects
    # elsewhere in the photograph. Absence of further faces is checked separately.
    inner = enclosing_frame(rows,[heading])
    if inner:
        left,top,right,bottom = inner
        while top>0 and max(rows[top-1][left:right])<168:
            top-=1
        while bottom<len(rows) and max(rows[bottom][left:right])<168:
            bottom+=1
    return [left,top,right,bottom]


def panel_view(data, material, rows, lines):
    """Identify the face caption and account for the contents of its bounded label."""
    if material["role"] != "package_photos":
        return None
    headings = [(s,box) for s,box in lines if FACE_CAPTION.fullmatch(compact(s))]
    if len(headings)!=1 or any(FOREIGN_SOURCE.search(compact(s)) for s,_ in lines):
        return None
    raw, guess = headings[0]
    match = FACE_CAPTION.fullmatch(compact(raw))
    h, w = len(rows), len(rows[0])
    frame = border_box(rows,guess)
    if not frame:
        return None
    l,t,r,b = frame
    # Trace the four physical outlines. A cut needs two transverse outlines
    # ending at the image edge, plus uninterrupted stock on that open side.
    edges = {}
    for side, segment, exterior in (
        ("top",rows[t][l:r],rows[t-1][l:r] if t else None),
        ("bottom",rows[b-1][l:r],rows[b][l:r] if b<h else None),
        ("left",bytes(row[l] for row in rows[t:b]),bytes(row[l-1] for row in rows[t:b]) if l else None),
        ("right",bytes(row[r-1] for row in rows[t:b]),bytes(row[r] for row in rows[t:b]) if r<w else None)):
        solid = max(segment)<168
        if solid != (exterior is not None) or (solid and any(out-edge<12 for out,edge in zip(exterior,segment))):
            return None
        edges[side] = solid
    if sum(edges.values()) < 3:
        return None
    # The middle of the first non-border row gives the panel stock and its span.
    mid = (l+r)//2
    top = next((y for y in range(t,b) if rows[y][mid] >= 170),None)
    if top is None:
        return None
    shade = rows[top][mid:mid+1]
    left, right = rows[top].find(shade,l,r), rows[top].rfind(shade,l,r)+1
    if rows[top][left:right].strip(shade) or (edges["left"] != (left>l)) or (edges["right"] != (right<r)):
        return None
    bottom = next((y for y in range(b-1,top,-1) if rows[y][left:left+1] == shade),None)
    if bottom is None or any(row[left:left+1]!=shade or row[right-1:right]!=shade for row in rows[top:bottom+1]):
        return None
    # A caption may be printed directly beside the data or above an inset.
    groups = ink_bands(rows,[left,top,right,bottom+1],shade)
    insets = [(g,inner) for g in groups if (inner := inset_interior(rows,g))]
    fields = [line for line in lines if line!=headings[0]]
    if any(FACE_CAPTION.search(compact(s)) for s,_ in fields):
        return None
    if len(insets)==1 and len(groups)==2:
        inset,(inside,paper) = insets[0]
        cap = band_box(next(g for g in groups if g is not inset))
        field_bands = None
    elif not insets and fields and all(PRODUCT_KEY.match(compact(s)) for s,_ in fields):
        # A caption on an otherwise empty sheet has no independently bound
        # product information to establish this direct-print layout.
        near = [g for g in groups if max(abs(a-z) for a,z in zip(band_box(g),guess))<2*(g[-1][0]-g[0][0]+1)]
        if len(near)!=1:
            return None
        cap = band_box(near[0])
        inside,paper = [left,top,right,bottom+1],shade
        field_bands = [g for g in groups if g is not near[0]]
    else:
        return None
    pad = max(6,cap[3]-cap[1])
    if max(abs(a-z) for a,z in zip(cap,guess)) > 2*pad:
        return None
    crop = [max(left,cap[0]-pad),max(top,cap[1]-pad),min(right,cap[2]+pad),min(bottom+1,cap[3]+pad)]
    read = [compact(s) for s,_ in lines_by_row(recognize(data,material,crop,scale=1))]
    if read != [compact(raw)]:
        return None
    clear,only_print,accounted = inspect_label(data,material,rows,inside,paper,fields,cap[3]-cap[1],field_bands)
    if not clear:
        return None
    if field_bands is not None and not accounted:
        return None
    single_view = only_print and smooth_background(rows,frame,jpeg=material.get("media_type")=="image/jpeg")
    return dict(face=FACE_NAMES[match[1]],raw=raw,title=cap,frame=[l,t,r,b],edges=edges,
                label=inside,single_view=single_view,exhaustive=all(edges.values()) and single_view and accounted)


def inspect(data, material, log, observer):
    ocr = recognize(data,material)
    rows = pixel_rows(ocr)
    w,h = ocr["width"],ocr["height"]
    lines = [(compact(raw).upper(),pixels(box,w,h)) for raw,box in lines_by_row(ocr)]
    log["ocr"] = ocr
    view = panel_view(data,material,rows,lines) if observer is main_face else None
    if view:
        log["panel_view"] = view
        boxes = {"面标题":view["title"],"包装区域":view["frame"]}
        if view["face"] != "front":
            status = "other" if view["exhaustive"] else "unknown"
            basis = "包装面标题已局部重读。" if status=="other" else "已见非主面，其他区域仍可能含有主面。"
        else:
            l,t,r,b = view["frame"]
            boxes.update(top=[l,t,r,t+1],bottom=[l,b-1,r,b],left=[l,t,l+1,b],right=[r-1,t,r,b])
            cut = next((k for k,v in view["edges"].items() if not v),None)
            if cut:
                boxes["裁切处"] = boxes.pop(cut)
                status = "cut" if view["single_view"] else "unknown"
                basis = "主面两条横截外轮廓在画幅边缘终止。" if status=="cut" else "已见裁切主面，其他区域仍未核实。"
            else:
                status,basis = "complete","主面标题与包装面已绑定，四条连续外轮廓及外侧背景完整。"
    else:
        status,basis,boxes = observer(rows,lines,log,data=data,material=material)
    source = {k:material[k] for k in ("material_id","page_index")}
    return Scene(source=source,status=status,basis=basis,regions={
        key:dict(source,bbox=normalize(box,w,h)) for key,box in boxes.items()})


def main_face(rows, lines, log, *, data=None, material=None):
    if any(FOREIGN_SOURCE.search(s) for s,_ in lines) or sum(bool(FACE_CAPTION.fullmatch(s)) for s,_ in lines)>1:
        return "unknown","画面有独立来源或多个面标题，主面归属未获独立确认。",{}
    fronts = [b for s,b in lines if s in ("包装资料/正面","包装主面","外包装正面")]
    sides = [b for s,b in lines if s in ("包装资料/侧面","包装资料/背面","包装资料/左面","包装资料/右面")]
    regions = {}
    jpeg = bool(data and data.startswith(b"\xff\xd8\xff"))
    # Only a single bounded view establishes a definite other-face finding.
    if len(sides)==1 and not fronts:
        frame=enclosing_frame(rows,sides)
        if frame and clear_face(rows,[0,0,len(rows[0]),len(rows)],255,[frame]):
            return "other","可辨且独立的非主面包装视图。",{"面标题":sides[0],"包装区域":frame}
        if frame and jpeg:
            from .f02_identity import jpeg_clear_face
            from .r035 import jpeg_surface_clear
            if (jpeg_clear_face(rows,[0,0,len(rows[0]),len(rows)],255,[frame])
                    or jpeg_surface_clear(data,rows,[0,0,len(rows[0]),len(rows)],255,[frame])):
                return "other","可辨且独立的非主面包装视图。",{"面标题":sides[0],"包装区域":frame}
    if len(fronts)!=1 or sides:
        return "unknown","未唯一确认包装主面。",regions
    regions["主面标题"] = fronts[0]
    w,h=len(rows[0]),len(rows)
    histogram=Counter(b"".join(rows))
    shades=[s for s in histogram if 170<s<250]
    if not shades:
        return "unknown","未确认标题所属的包装面。",regions
    shade=max(shades,key=histogram.get)
    token=bytes([shade])
    spans=[(y,row.find(token),row.rfind(token)+1) for y,row in enumerate(rows) if token in row]
    left,right=min(a for _,a,_ in spans),max(b for _,_,b in spans)
    top,bottom=spans[0][0],spans[-1][0]+1
    box=[left,top,right,bottom]
    cap=fronts[0]
    if not (left<=cap[0]<cap[2]<=right and top<=cap[1]<cap[3]<=bottom
            and histogram[shade]>.65*(right-left)*(bottom-top)):
        return "unknown","面标题与单一平面区域未能绑定。",regions
    regions["包装主面"]=box
    horizontal={"top":(top,-1),"bottom":(bottom-1,1)}
    vertical={"left":(left,-1),"right":(right-1,1)}
    flags={}
    for key,(pos,step) in horizontal.items():
        for delta in range(1,7):
            y=pos+step*delta
            if 0<y<h-1 and max(rows[y][left:right])<168 and any(
                    0<=yy<h and min(rows[yy][left:right])>=248 for yy in (y+step*d for d in range(1,7))):
                regions[key]=[left,y,right,y+1]
                break
        flags[key]=key in regions
    for key,(pos,step) in vertical.items():
        for delta in range(1,7):
            x=pos+step*delta
            if 0<x<w-1 and all(row[x]<168 for row in rows[top:bottom]) and any(
                    0<=xx<w and all(row[xx]>=248 for row in rows[top:bottom]) for xx in (x+step*d for d in range(1,7))):
                regions[key]=[x,top,x+1,bottom]
                break
        flags[key]=key in regions
    log["boundary_checks"]=flags
    if all(flags.values()):
        return "complete","主面四边均有连续外轮廓与可见外侧背景。",regions
    # A fill ending near a photo margin alone is inconclusive. Both transverse
    # outlines must run into that image edge, with the enclosed fill cut open.
    for key,edge,transverse in (("left",left==0,("top","bottom")),("right",right==w,("top","bottom")),
                                ("top",top==0,("left","right")),("bottom",bottom==h,("left","right"))):
        if edge and all(flags[k] for k in transverse):
            regions["裁切处"]={"left":[0,top,1,bottom],"right":[w-1,top,w,bottom],
                              "top":[left,0,right,1],"bottom":[left,h-1,right,h]}[key]
            return "cut","两条横截轮廓延伸至画幅边缘，主面在该处被截断。",regions
    bands={"left":[max(0,left-6),top,min(w,left+6),bottom],"right":[max(0,right-6),top,min(w,right+6),bottom],
           "top":[left,max(0,top-6),right,min(h,top+6)],"bottom":[left,max(0,bottom-6),right,min(h,bottom+6)]}
    for side,visible in flags.items():
        if not visible:
            regions["待核边界_"+side]=bands[side]
    return "unknown","已定位主面，但存在未获核实的外轮廓。",regions


def tag_connection(rows, lines, log, *, data=None, material=None):
    labels={"附签":"tag","HANGTAG":"tag","商品本体":"object","外包装":"object","OUTERPACKAGE":"object","PRODUCT":"object","CONNECTOR":"connector"}
    frames={}
    for s,b in lines:
        if s in labels:
            key=labels[s]
            frame=enclosing_frame(rows,[b])
            if not frame or key in frames:
                return "unknown","标签或对象边界未唯一定位。",{}
            frames[key]=frame
    h,w=len(rows),len(rows[0])
    jpeg = bool(data and data.startswith(b"\xff\xd8\xff"))
    def sheet_clear(ignored):
        if clear_face(rows,[0,0,w,h],255,ignored):
            return True
        if not jpeg:
            return False
        from .f02_identity import jpeg_clear_face
        from .r035 import jpeg_surface_clear
        return (jpeg_clear_face(rows,[0,0,w,h],255,ignored)
                or jpeg_surface_clear(data,rows,[0,0,w,h],255,ignored))
    bounded=all(3<l<r<w-3 and 3<t<b<h-3 for l,t,r,b in frames.values())
    clean=bounded and sheet_clear(list(frames.values()))
    if set(frames)=={"tag","object"}:
        a,b=sorted(frames.values(),key=lambda x:x[0])
        if a[2]>=b[0]:
            return "unknown","两载体轮廓重叠，连接区域未确认。",frames
        link,stroke=connection_profile(rows,a[2],b[0],max(a[1],b[1])+4,min(a[3],b[3])-4,True)
        if link:
            log["connection"]=link
            frames["连接区"]=link["relation_px"]
            if link["basis"]=="continuous_stroke_touches_both_frames":
                return "linked","同帧连续线触及附签及对象两个轮廓。",frames
            if link.get("occlusion_px"):
                frames["遮挡"]=link["occlusion_px"]
            if link.get("gap_px") and bounded and sheet_clear(
                    [a,b,*([x,y,x+1,end] for x,y,end in stroke)]):
                return "detached","两端可见且中间有完整间隙。",frames
        if clean:
            return "detached","载体与附签之间为完整空白，外周没有其他连接件。",frames
    if clean and set(frames)=={"connector"}:
        # Account for every visible mark: a caption and one isolated horizontal
        # part inside a closed component view, with no tag or object in frame.
        l,t,r,b=frames["connector"]
        cap=next(bb for raw,bb in lines if raw=="CONNECTOR")
        strokes=[(y,row.find(bytes([0])*40,l+4,r-4)) for y,row in enumerate(rows[t+4:b-4],t+4)
                 if y>cap[3]+4 and bytes([0])*40 in row[l+4:r-4]]
        if strokes:
            x=min(start for _,start in strokes)
            end=max(rows[y].find(bytes([255]),start,r-4) for y,start in strokes)
            part=[x,strokes[0][0],end,strokes[-1][0]+1]
            if end>x and clear_face(rows,[l+4,t+4,r-4,b-4],255,[cap,part]):
                frames["连接件"]=part
                return "connector_only","单独展示连接件，图内没有附签或载体。",frames
        return "unknown","独立连接件视图的内容未获确认。",frames
    if clean and len(frames)==1:
        status="tag_only" if "tag" in frames else "object_only"
        return status,"完整画面仅显示一个独立载体，周围为空白。",frames
    return "unknown","同帧连接处、附签或相连对象未能确认。",frames


def inspect_front(data,material,log):
    return inspect(data,material,log,main_face)


def inspect_tag(data,material,log):
    return inspect(data,material,log,tag_connection)

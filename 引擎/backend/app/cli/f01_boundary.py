"""Inspect outlined flat package faces and connections within a single image."""
from collections import Counter

from app.rules.f01_boundary import Scene
from .b001_extract import compact, connection_profile, enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r021 import clear_face


def inspect(data, material, log, observer):
    ocr = recognize(data,material)
    rows = pixel_rows(ocr)
    w,h = ocr["width"],ocr["height"]
    lines = [(compact(raw).upper(),pixels(box,w,h)) for raw,box in lines_by_row(ocr)]
    log["ocr"] = ocr
    status,basis,boxes = observer(rows,lines,log)
    source = {k:material[k] for k in ("material_id","page_index")}
    return Scene(source=source,status=status,basis=basis,regions={
        key:dict(source,bbox=normalize(box,w,h)) for key,box in boxes.items()})


def main_face(rows, lines, log):
    fronts = [b for s,b in lines if s in ("包装资料/正面","包装主面","外包装正面")]
    sides = [b for s,b in lines if s in ("包装资料/侧面","包装资料/背面","包装资料/左面","包装资料/右面")]
    regions = {}
    # Only a single bounded view establishes a definite other-face finding.
    if len(sides)==1 and not fronts:
        frame=enclosing_frame(rows,sides)
        if frame and clear_face(rows,[0,0,len(rows[0]),len(rows)],255,[frame]):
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


def tag_connection(rows, lines, log):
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
    bounded=all(3<l<r<w-3 and 3<t<b<h-3 for l,t,r,b in frames.values())
    clean=bounded and clear_face(rows,[0,0,w,h],255,list(frames.values()))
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
            if link.get("gap_px") and bounded and clear_face(rows,[0,0,w,h],255,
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

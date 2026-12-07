"""Bind each named field independently to a closed label on a visible surface."""
import re

from app.rules.r021 import LabelField, LabelPage
from .annotation_lines import page_box
from .b001_extract import filled_package_face, encloses, enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r008 import clear_panel


KEY = re.compile(r"^\s*(型\s*号|材\s*料\s*编\s*号)(?:\s*[:：。]|\s+|$)")


def face_around(rows,frame):
    """Find the supporting flat surface outside both sides of the candidate label."""
    l,t,r,b=frame
    h,w=len(rows),len(rows[0])
    if l<6 or r+6>=w:
        return None
    y=(t+b)//2
    shade=rows[y][l-5]
    if shade!=rows[y][r+4] or shade<175:
        return None
    swatch=bytes([shade])
    left=len(rows[y][:l-4].rstrip(swatch))
    right=w-len(rows[y][r+4:].lstrip(swatch))
    if left<1 or right>=w or left>=l-5 or right<=r+4:
        return None
    def sides(line):
        return (line[left]==line[right-1]==shade and line[left-1]!=shade and line[right]!=shade)
    top,bottom=y,y+1
    while top>0 and sides(rows[top-1]):
        top-=1
    while bottom<h and sides(rows[bottom]):
        bottom+=1
    if 0<top<t and b<bottom<h:
        return [left,top,right,bottom],shade
    return None


def jpeg_face(rows,frame):
    from statistics import median

    # Existing exact geometry remains authoritative whenever available.
    exact=face_around(rows,frame)
    if exact:return exact
    l,t,r,b=frame;w=len(rows[0]);h=len(rows)
    if min(l,t,w-r,h-b)<13:return None
    y=(t+b)//2
    a=median(rows[y][l-12:l-5]);z=median(rows[y][r+5:r+12])
    if min(a,z)<175 or abs(a-z)>3:return None
    shade=round((a+z)/2)
    # Require the same pair of long straight, contrasted edges at three heights.
    def run(row):
        left=l-8;right=r+8
        while left>=2 and abs(row[left-1]-shade)<=7:left-=1
        while right<w-2 and abs(row[right]-shade)<=7:right+=1
        if left>=l-8 or right<=r+8 or left<4 or right+4>=w:return
        if min(abs(median(row[left-4:left])-shade),abs(median(row[right:right+4])-shade))<9:return
        return left,right
    sample=[run(rows[yy]) for yy in (t+3,y,b-4)]
    if not all(sample):return
    left,right=sample[1]
    if any(abs(i-left)>1 or abs(j-right)>1 for i,j in sample):return
    def sides(row):
        for inner,outer in [(row[left+2:left+6],row[left-5:left-1]),(row[right-6:right-2],row[right+1:right+5])]:
            if abs(median(inner)-shade)>7 or abs(median(outer)-shade)<9:return False
        return True
    top=y;bottom=y+1
    while top>0 and sides(rows[top-1]):top-=1
    while bottom<h and sides(rows[bottom]):bottom+=1
    if 2<top<t and b<bottom<h-2:
        # Require top and bottom contrast across most sampled columns, independent of side edges.
        col=range(left+8,right-8,8)
        for yin,youts in ((top+2,(top-3,top-2,top-1,top)),(bottom-3,(bottom-1,bottom,bottom+1,bottom+2))):
            n=sum(abs(rows[yin][x]-shade)<=7 and any(0<=yy<h and abs(rows[yy][x]-shade)>=7 for yy in youts) for x in col)
            if n<.90*len(col):return
        return [left,top,right,bottom],shade


def clear_face(rows,face,shade,ignored):
    left,top,right,bottom=face
    fill=bytes([shade])
    for y in range(top+2,bottom-2):
        strip=bytearray(rows[y][left:right])
        for l,t,r,b in ignored:
            if t-4<=y<b+4:
                a=max(0,l-left-4)
                end=min(len(strip),r-left+4)
                if a<end:
                    strip[a:end]=fill*(end-a)
        if strip.count(shade)!=len(strip):
            return False
    return True


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=recognize(data,material)
    rows=pixel_rows(page)
    log["ocr"]=page
    w,h=page["width"],page["height"]
    lines=[(s,pixels(b,w,h)) for s,b in lines_by_row(page)]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    def result(basis,fields=(),face=None,complete=False):
        return LabelPage(source=ref(face) if face else src,fields=list(fields),complete=complete,basis=basis)

    from .f01_boundary import FACE_CAPTION
    face_captions = [box for text, box in lines if material["role"] == "package_photos"
                     and FACE_CAPTION.fullmatch("".join(text.split()))]
    if not face_captions and not any(re.match(r"^(包装资料|包装标签|附签|外包装|OUTERPACKAGE)(?:/|档案|$)",
                                              "".join(s.split()).upper()) for s,_ in lines):
        return result("材料中的标签载体未确认。")
    fields=[]
    frames={}
    log["fields"]=[]
    for raw,box in lines:
        match=KEY.match(raw)
        if not match:
            continue
        name="".join(match[1].split())
        frame=enclosing_frame(rows,[box])
        info=dict(name=name,field_px=box,candidate_frame_px=frame)
        log["fields"].append(info)
        fields.append(LabelField(name=name,source=ref(box),boundary=None))
        if frame:
            frames.setdefault(tuple(frame),[]).append((fields[-1],info))

    valid=[]
    words=[]
    for line in page["lines"]:
        for word in line["words"]:
            x,y,ww,hh=word["rect"]
            words.append([round(x),round(y),round(x+ww),round(y+hh)])
    for frame,group in frames.items():
        surface=jpeg_face(rows,frame) if material["media_type"]=="image/jpeg" else face_around(rows,frame)
        if not surface:
            continue
        # Unexplained interior borders or patches preclude treating an outer
        # enclosing rectangle as one label. Only recognized target rows are masked.
        boxes=[info["field_px"] for _,info in group]
        ink=[word for word in words if any(encloses(box,word) for box in boxes)]
        crop=recognize(data,material,frame)
        local=[KEY.match(raw) for raw,_ in lines_by_row(crop)]
        names=["".join(m[1].split()) for m in local if m]
        if sorted(names)!=sorted(f.name for f,_ in group):
            continue
        for line in crop["lines"]:
            for word in line["words"]:
                x,y,ww,hh=word["rect"]
                local_box=[x/crop["width"],y/crop["height"],(x+ww)/crop["width"],(y+hh)/crop["height"]]
                mapped=page_box(local_box,frame)
                if any(min(mapped[3],b[3])>max(mapped[1],b[1]) and min(mapped[2],b[2])>max(mapped[0],b[0]) for b in boxes):
                    ink.append(mapped)
        from .r008 import jpeg_list_panel_clear
        if not clear_panel(rows,frame,ink) and not (material["media_type"]=="image/jpeg" and jpeg_list_panel_clear(rows,frame,ink)):
            continue
        for field,info in group:
            info.update(label_px=frame,face_px=surface[0],crop_lines=crop["lines"])
            fields[fields.index(field)]=LabelField(name=field.name,source=field.source,boundary=ref(frame))
        valid.append((frame,surface))

    # A caption independently identifying the package face can establish a
    # visible bare surface. Require every other pixel to be explained.
    if not valid and {f.name for f in fields}=={"型号","材料编号"}:
        captions=[box for text,box in lines if "".join(text.split()).upper() in {"外包装","OUTERPACKAGE"}]
        for caption in captions:
            face,proof=filled_package_face(rows,caption)
            boxes=[info["field_px"] for info in log["fields"]]
            if face and all(encloses(face,b) for b in boxes):
                allowed=[word for word in words if any(encloses(b,word) for b in [caption,*boxes])]
                if clear_face(rows,face,proof["face_shade"],allowed):
                    return result("包装面完整可见，字段直接印在面上，未见独立标签边界。",fields,face,True)
    if not valid or any(field.boundary is None for field in fields):
        return result("可见字段未能绑定到独立且完整的标签边界。",fields)
    face,shade=valid[0][1]
    excluded=[frame for frame,_ in valid] + face_captions
    for text,box in lines:
        if "".join(text.split()).startswith(("运输记录","包装资料","外包装","OUTERPACKAGE")):
            excluded.append(box)
    complete=all(surface==(face,shade) for _,surface in valid) and clear_face(rows,face,shade,excluded)
    if not complete and material["media_type"]=="image/jpeg" and all(surface==(face,shade) for _,surface in valid):
        from .f02_identity import jpeg_clear_face
        from .r035 import jpeg_surface_clear
        complete=(jpeg_clear_face(rows,face,shade,excluded)
                  or jpeg_surface_clear(data,rows,face,shade,excluded))
    log["face_clear_outside_labels"]=complete
    return result("已检查完整平整包装面及标签内可见内容。" if complete else "标签以外仍有未确认区域。",
                  fields,face,complete)

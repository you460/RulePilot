"""Locate the field on a visible packaging surface or geometrically attached tag."""
import re

from app.rules.b001_normalization import normalize_model, normalize_text
from app.rules.r060 import Placement, ROLES
from .annotation_lines import page_box
from .b001_extract import compact, connection_profile, encloses, enclosing_frame, lines_by_row, normalize, pixel_rows, pixels, recognize
from .r008 import clear_panel, jpeg_list_panel_clear
from .r021 import clear_face
from .r035 import jpeg_surface_clear, opaque_patch, panels

FIELD=re.compile(r"^\s*(型\s*号|批\s*次)(?:\s*[:：。·]\s*|\s+|$)(.*)$")
OUTER={"外包装","OUTERPACKAGE"}


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    scope={}
    def fact(basis,carrier="unknown",status="unconfirmed",field=None,value=None,regions=()):
        return Placement(source=src,carrier=carrier,status=status,field=field,value=value,regions=list(regions),basis=basis,**scope)
    if material["role"] not in ROLES:
        return fact("材料角色不在本规则的载体范围内。")
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    w,h=ocr["width"],ocr["height"]
    log["ocr"]=ocr
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    lines=[(raw,pixels(b,w,h)) for raw,b in lines_by_row(ocr)]
    if not any(re.match(r"^(包装资料|包装标签|附签资料)(?:/|档案|$)",compact(raw)) for raw,_ in lines):
        return fact("材料中的包装或附签视图未确认。")
    captions=[box for raw,box in lines if compact(raw).upper() in OUTER]
    entries=[(raw,box,m) for raw,box in lines if (m:=FIELD.match(raw))]
    jpeg=material["media_type"]=="image/jpeg"
    surfaces=list(panels(rows,jpeg=jpeg))
    if len(entries)>1 or len(captions)>1:
        return fact("字段或载体边界无法唯一绑定。")
    if entries:
        raw,box,match=entries[0]
        frame=enclosing_frame(rows,[box])
    else:
        raw=box=match=None
        frame=surfaces[0][0] if len(surfaces)==1 and not captions else None
    if not frame:
        return fact("字段所在区域边界未确认。",field=ref(box) if box else None)
    log.update(field_frame_px=frame,page_read=raw)
    regions=[ref(frame)]
    carrier="unknown"
    accounted=False
    joint=[]
    if captions:
        caption=captions[0]
        package=enclosing_frame(rows,[caption])
        if package and package!=frame:
            regions.extend([ref(caption),ref(package)])
            log["package_px"]=package
            if encloses(package,frame):
                carrier="package"
            else:
                a,b=sorted([package,frame],key=lambda v:v[0])
                link,joint=connection_profile(rows,a[2],b[0],max(a[1],b[1])+4,min(a[3],b[3])-4,False)
                if link and link["basis"]=="continuous_stroke_touches_both_frames":
                    log["connection"]=link
                    regions.append(ref(link["relation_px"]))
                    carrier="tag"
                    accounted=True
    elif len(surfaces)==1 and (frame==surfaces[0][0] or (jpeg and max(abs(a-b) for a,b in zip(frame,surfaces[0][0]))<=3)) and material["role"]=="package_photos":
        sframe,(face,shade)=surfaces[0]
        admin=[bb for s,bb in lines if re.fullmatch(r"运输记录[0-9]+批次备注[A-Za-z0-9]+",compact(s))]
        x0,y0,x1,y1=face
        bounded=all(sum(abs(v-shade)<=3 for v in rows[y][x0:x1])<(x1-x0)*.1 for y in (y0-1,y1)) if jpeg else all(rows[y][x0:x1].count(shade)<(x1-x0)*.1 for y in (y0-1,y1))
        if bounded and (clear_face(rows,face,shade,[sframe,*admin]) or
                        (jpeg and jpeg_surface_clear(data,rows,face,shade,[sframe,*admin]))):
            regions.append(ref(face))
            log["surface_px"]=face
            carrier="package"
            accounted=True
    l,t,r,b=frame
    crop=recognize(data,material,frame)
    log["crop_ocr"]=crop
    local=list(lines_by_row(crop))
    mask=opaque_patch(rows,[l+4,t+4,r-4,b-4])
    if mask:
        log["mask_px"]=mask
        return fact("字段区可见遮挡，无法确认实际型号。",carrier,field=ref(mask),regions=regions)
    if match is None or len(local)!=1:
        return fact("字段名称或读数未确认。",carrier,field=ref(box) if box else None,regions=regions)
    second=FIELD.match(local[0][0])
    zbox=page_box(local[0][1],frame)
    if (not second or compact(match[1])!=compact(second[1]) or
            min(box[2],zbox[2])<=max(box[0],zbox[0]) or abs((box[1]+box[3])-(zbox[1]+zbox[3]))>2*(box[3]-box[1])):
        return fact("整页及局部复读未能确认同一字段。",carrier,field=ref(box),regions=regions)
    name=compact(match[1])
    norm=normalize_model if name=="型号" else normalize_text
    value=match[2].strip()
    if not value or not norm(value) or norm(value)!=norm(second[2]):
        return fact("字段值未获一致复读。",carrier,field=ref(box),regions=regions)
    ink=[]
    for reading,region in ((ocr,None),(crop,frame)):
        for line in reading["lines"]:
            for word in line["words"]:
                x,y,ww,hh=word["rect"]
                bb=[x,y,x+ww,y+hh]
                if region:
                    bb=page_box(normalize(bb,reading["width"],reading["height"]),region)
                if encloses(frame,bb):
                    ink.append(bb)
    ink.extend([x,y,x+1,end] for x,y,end in joint)
    additional=[s for s,bb in lines if encloses(frame,bb) and s!=raw]
    if additional:
        return fact("区域内另有未绑定到复读行的文字。",carrier,field=ref(box),regions=regions)
    series=[(m[1],int(m[2]),int(m[3]),bb) for s,bb in lines
            for m in re.finditer(r"(外包装|附签)第([0-9]{1,3})面[/，,]?共([0-9]{1,3})面",compact(s))]
    if len(series)==1 and ((carrier=="package" and series[0][0]=="外包装") or
                           (carrier=="tag" and series[0][0]=="附签")):
        kind,index,total,bb=series[0]
        marker=f"第{index}面/共{total}面"
        region=[max(0,bb[0]-8),max(0,bb[1]-10),min(w,bb[2]+8),min(h,bb[3]+10)]
        zoom=recognize(data,material,region)
        log["series_crop"]=dict(region=region,ocr=zoom)
        if 1<=index<=total and sum(marker in compact(line["text"]) for line in zoom["lines"])==1:
            scope.update(face_number=index,face_total=total)
            log["visible_face_series"]=dict(carrier=kind,index=index,total=total,caption_px=bb)
            regions.append(ref(bb))
    if not clear_panel(rows,frame,ink) and not (jpeg and jpeg_list_panel_clear(rows,frame,ink)):
        return fact("字段区还有未解释的像素。",carrier,field=ref(box),regions=regions)
    if name=="型号":
        return fact("可见型号字段已复读，载体位置按独立边界和连接关系核验。",carrier,"present",ref(box),value,regions)
    if accounted and not series:
        # A bounded field and an unqualified front view can document one of the
        # two prescribed locations. A partial or numbered view needs more evidence.
        titles=[bb for s,bb in lines if re.match(r"^(?:包装资料|包装标签|附签资料)/正面",compact(s))]
        limited=any(re.search(r"局部|裁切|裁剪|缺页|缺面|待补|未提交|未拍摄|不完整|另见|见背面|第.{0,6}[页面]|共.{0,6}[页面]",compact(s))
                    for s,_ in lines)
        if len(titles)==1 and not limited:
            scope["complete_front_field"]=True
            regions.append(ref(titles[0]))
    return fact(f"该区域完整读到批次 {value}。",carrier,"absent" if accounted else "unconfirmed",ref(box),regions=regions)

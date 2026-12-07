"""Read package/tag fields and graphics in their own closed source regions."""
import re
from app.rules.f10_boundary import BoundaryPage,Surface
from .b001_extract import compact,connection_profile,encloses,normalize,pixel_rows,recognize
from .count_geometry import align_text
from .f04_geometry import inspect_carrier
from .f05_shapes import dark_silhouette,square
from .f06_steps import thin_frame
from .f09_spec import reading
from .r008 import clear_panel, jpeg_panel_clear
from .r026 import bounds,components,is_disk,is_ring

TITLES={"包装正面":("package","front"),"外包装正面":("package","front"),"外包装/正面":("package","front"),
        "包装资料/正面":("package","front"),"练习盒正面":("package","front"),"包装背面":("package","back"),
        "包装":("package",None),"外包装":("package",None),"包装全貌":("package",None),
        "包装资料":("package",None),"包装标签":("package",None),"附签":("tag",None),
        "固定附签":("tag",None),"附签全貌":("tag",None),"附签正面":("tag","front")}
NUMBER=re.compile(r"材料编号[:：]?([A-Za-z0-9][A-Za-z0-9./一—-]{0,47})")
ADMIN=re.compile(r"(?:批次号?|型号|商品名称|品名|生产地)[:：]?[\w.一—-]+")

def field_text(value):
    # The small colon after a field heading can OCR as a middle dot at 2x.
    return re.sub(r"^(材料编号|批次号?|型号|商品名称|品名|生产地)[:·.。]",r"\1",value)


def content(data,rows,frame,text_boxes,ref):
    l,t,r,b=frame
    patch=[row[l+4:r-4] for row in rows[t+4:b-4]]
    rings=[]
    accounted=list(text_boxes)
    for spans in components(patch,re.compile(rb"[\x00-\xee]+")):
        spans=[(y+t+4,a+l+4,z+l+4) for y,a,z in spans]
        box=bounds(spans)
        if any(encloses([a-3,c-3,d+3,e+3],box) for a,c,d,e in text_boxes):
            continue
        ink=dark_silhouette(rows,spans)
        if not ink:
            continue
        shape=bounds(ink)
        if min(shape[2]-shape[0],shape[3]-shape[1])<12:
            continue
        if is_ring(ink,shape):
            rings.append(ref(shape))
        elif not (is_disk(ink,shape) or square(ink,shape)):
            continue
        accounted.append(box)
    return rings,jpeg_panel_clear(data,rows,frame,accounted)

def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    page=BoundaryPage(source=src)
    role=material["role"]
    if role not in {"package_photos","tag_photos","product_photos"}:
        return page
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    log["ocr"]=ocr
    w,h=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    global_lines=reading(ocr)
    frames=set()
    for text,box,words in global_lines:
        if not any(k in compact(text) for k in TITLES):
            continue
        for target in [box]+[bb for _,bb in words]:
            if any(encloses(f,target) for f in frames):
                continue
            f=thin_frame(rows,target)
            if f and min(f[:2])>0 and f[2]<w and f[3]<h:
                frames.add(tuple(f))
    by_frame={}
    for frame in sorted(frames):
        local=recognize(data,material,frame)
        log.setdefault("panels",[]).append(dict(frame=frame,lines=local["lines"]))
        lines=reading(local,frame)
        titles=[(compact(v),bb) for v,bb,_ in lines if compact(v) in TITLES]
        if len(titles)!=1:
            continue
        title,title_box=titles[0]
        carrier,face=TITLES[title]
        if carrier=="package" and role=="tag_photos" and len(frames)==1:
            continue
        surface=dict(source=ref(frame),carrier=carrier,face=face,whole=title.endswith("全貌"),number="unknown")
        text_boxes=[align_text(rows,title_box) or title_box]
        for v,bb,_ in lines:
            text=field_text(compact(v))
            number=NUMBER.fullmatch(text)
            if not number and not ADMIN.fullmatch(text):
                continue
            # Global OCR sometimes joins aligned text from distinct panels.
            peers=[compact("".join(word for word,wb in words if encloses(frame,wb))) for _,gb,words in global_lines
                   if min(gb[3],bb[3])>max(gb[1],bb[1])]
            if text not in {field_text(peer) for peer in peers}:
                a,c,d,e=bb
                hrow=max(8,e-c)
                region=[max(frame[0]+2,a-hrow),max(frame[1]+2,c-hrow//2),
                        min(frame[2]-2,d+hrow),min(frame[3]-2,e+hrow//2)]
                zoom=recognize(data,material,region)
                log.setdefault("field_crops",[]).append(dict(region=region,lines=zoom["lines"]))
                if text not in {field_text(compact(v)) for v,_,_ in reading(zoom)}:
                    continue
            if number:
                surface["number"]="present"
                surface["number_region"]=ref(bb)
            text_boxes.append(align_text(rows,bb) or bb)
        surface["rings"],surface["marks_complete"]=content(data,rows,frame,text_boxes,ref)
        if surface["number"]!="present" and surface["marks_complete"]:
            surface["number"]="absent"
        by_frame[frame]=surface
    packages=[f for f,s in by_frame.items() if s["carrier"]=="package"]
    tags=[f for f,s in by_frame.items() if s["carrier"]=="tag"]
    if len(packages)==1:
        for tag in tags:
            a,b=sorted((packages[0],tag))
            proof,_=connection_profile(rows,a[2],b[0],max(a[1],b[1])+4,min(a[3],b[3])-4,True)
            if proof:
                log.setdefault("links",[]).append(proof)
                link={"continuous_stroke_touches_both_frames":"attached","two_terminated_free_ends_and_open_gap":"detached"}.get(proof["basis"],"unknown")
                by_frame[tag]["link"]=link
                by_frame[tag]["link_region"]=ref(proof["relation_px"])
    surfaces=[Surface(**fields) for fields in by_frame.values()]
    if not any(s.number=="present" and (s.carrier=="package" or s.link!="unknown") for s in surfaces
               ) and any("材料编号" in compact(v) for v,_,_ in global_lines):
        # The public-style nested package/label uses a separate field frame.
        old=inspect_carrier(data,material,log.setdefault("nested",{}))
        if old.number and old.carrier!="unknown":
            tag=old.carrier!="package"
            region=old.regions.get("label_bbox" if tag else "package_bbox") or old.source
            surfaces.append(Surface(source=region,carrier="tag" if tag else "package",
                number="present",number_region=old.number,link=old.carrier if tag else "unknown",
                link_region=old.regions.get("relation_bbox")))
    return BoundaryPage(source=src,surfaces=surfaces,basis="按可见标题、载体边界和同页字段或图形取证。") if surfaces else page

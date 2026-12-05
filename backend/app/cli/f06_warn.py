"""Reuse two-scale OCR and keep independently framed package text together."""
import re

from app.rules.f06_warn import WarningPage, WarningPanel
from app.rules.r035 import Reading
from .b001_extract import encloses, lines_by_row, normalize, recognize, pixel_rows
from .count_geometry import align_text
from .r026 import INK, bounds, components
from .r008 import clear_panel
from .r021 import clear_face
from .r035 import panels as find_panels, opaque_patch, transcriptions


def glyph_text(text, words):
    # Windows OCR sometimes emits the radicals of 外 as two narrow characters.
    # Join only at the measured pitch of the surrounding full-width glyphs.
    for i in range(1,len(words)-2):
        left,a=words[i]
        right,b=words[i+1]
        prev=words[i-1][0]
        after=words[i+2][0]
        pitch=(after[0]-prev[0])/2
        if (a,b)==("夕","卜") and pitch>5 and abs(left[0]-prev[0]-pitch)<.18*pitch and right[2]-left[0]<1.12*pitch and text.count("夕卜")==1:
            text=text.replace("夕卜","外",1)
    return text


TITLE = re.compile(r"^(?:商品|产品)?(?:外包装|包装正面|包装背面|包装侧面|包装资料|包装标签|包装说明|包装警示|包装信息|包装|OUTERPACKAGE|PACKAGEFRONT)(?:[/／:： -].*|正面|背面|侧面)?$")


def flat_page(data,material,ocr,rows,log,src):
    """Read each verified text line on a simple sheet with at most one visible frame."""
    width,height=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,width,height))
    frames=[]
    for spans in components(rows,INK):
        l,t,r,b=bounds(spans)
        if r-l<width*.25 or b-t<height*.18 or l<1 or t<1 or r>=width or b>=height:
            continue
        # A thin enclosing rectangle has a continuous side on every intervening row.
        if (all(min(row[l:l+3])<145 and min(row[r-3:r])<145 for row in rows[t:b])
            and all(sum(v<145 for v in rows[y][l:r])>.94*(r-l) for y in (t,b-1))):
            frames.append([l,t,r,b])
    if len(frames)>1:
        return WarningPage(source=src,package=False,complete=False,panels=[],basis="多个文字框的包装面归属未确认。")
    frame=frames[0] if frames else [0,0,width,height]
    l,t,r,b=frame
    readings=[]
    explained=[]
    complete=bool(frames)
    recognized=transcriptions(ocr)
    mask=opaque_patch(rows,[l+4,t+4,r-4,b-4])
    log["flat"]=dict(frame_px=frame,mask_px=mask,crops=[])
    for initial,text,words in recognized:
        if not encloses(frame,initial):
            if not TITLE.fullmatch("".join(text.split()).upper()):
                complete=False
            continue
        box=align_text(rows,initial) or initial
        text=glyph_text(text,words)
        if TITLE.fullmatch("".join(text.split()).upper()):
            explained.append(box)
            continue
        pad=max(12,round((box[3]-box[1])*.7))
        region=[max(l+3,box[0]-pad),max(t+3,box[1]-pad),min(r-3,box[2]+pad),min(b-3,box[3]+pad)]
        if mask and mask[1]<box[3]+3 and box[1]-3<mask[3]:
            complete=False
            continue
        if region[0]>=region[2] or region[1]>=region[3]:
            complete=False
            continue
        crop=recognize(data,material,region)
        local=transcriptions(crop,region)
        log["flat"]["crops"].append(dict(region=region,ocr=crop))
        if not any(glyph_text(raw,tokens)==text for _,raw,tokens in local):
            complete=False
            continue
        # A corroborated warning can stand on a partially legible page.
        readings.append(Reading(source=ref(box),text=text))
        explained.append(box)
    complete=bool(complete and not mask and clear_panel(rows,frame,explained))
    panel=WarningPanel(source=ref(frame),complete=complete,readings=readings)
    return WarningPage(source=ref(frame) if frames else src,package=True,complete=complete,panels=[panel],
                       basis="完整单框包装及可见文案已核查。" if complete else "可见包装文案已定位，完整性未确认。")


def inspect_page(data, material, log):
    src = {k: material[k] for k in ("material_id","page_index")}
    def unknown(reason):
        return WarningPage(source=src, package=False, complete=False, panels=[], basis=reason)
    if material["role"] != "package_photos":
        return unknown("材料角色不属于包装图。")
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    log["ocr"]=ocr
    heads = ["".join(s.split()).upper() for s,_ in lines_by_row(ocr)]
    if not any(TITLE.fullmatch(s) for s in heads):
        return unknown("未能从图像确认包装载体。")
    panels = []
    width,height=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,width,height))
    first=transcriptions(ocr)
    frames=[]
    faces=set()
    log["panels"]=[]
    for frame,(face,shade) in find_panels(rows):
        frames.append(frame)
        faces.add((*face,shade))
        crop=recognize(data,material,frame)
        local=transcriptions(crop,frame)
        patch=opaque_patch(rows,[frame[0]+4,frame[1]+4,frame[2]-4,frame[3]-4])
        ink=[]
        readings=[]
        complete=not patch
        for box,text,words in first:
            if not encloses(frame,box):
                continue
            text=glyph_text(text,words)
            matches=[v for v in local if glyph_text(v[1],v[2])==text and
                     min(v[0][2],box[2])>max(v[0][0],box[0]) and
                     abs(v[0][1]+v[0][3]-box[1]-box[3])<=2*(box[3]-box[1])]
            if len(matches)!=1:
                complete=False
                continue
            second=matches[0]
            local.remove(second)
            boxes=[b for b,_ in words+second[2]]
            ink.extend(boxes)
            band=[frame[0],min(box[1],second[0][1])-4,frame[2],max(box[3],second[0][3])+4]
            if (patch and patch[1]<band[3] and band[1]<patch[3]) or not clear_panel(rows,band,boxes):
                complete=False
                continue
            readings.append(Reading(source=ref(box),text=text))
        complete=bool(complete and not local and clear_panel(rows,frame,ink))
        panels.append(WarningPanel(source=ref(frame),complete=complete,readings=readings))
        log["panels"].append(dict(frame_px=frame,patch_px=patch,crop=crop,complete=complete))
    if not faces:
        return flat_page(data,material,ocr,rows,log,src)
    if len(faces)!=1:
        return unknown("未能核实单一包装面的边界。")
    *face,shade=faces.pop()
    complete=all(p.complete for p in panels) and clear_face(rows,face,shade,frames)
    return WarningPage(source=ref(face),package=True,complete=complete,panels=panels,
                       basis="完整包装面及文字区域已核查。" if complete else "包装有遮挡、未确认文字或未解释的墨迹。")

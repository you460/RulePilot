"""Reuse two-scale OCR and keep independently framed package text together."""
import re

from app.rules.f06_warn import WarningPage, WarningPanel
from app.rules.r035 import Reading
from .b001_extract import encloses, lines_by_row, normalize, recognize, pixel_rows
from .count_geometry import align_text
from .r026 import INK, bounds, components
from .r008 import clear_panel, jpeg_panel_clear
from .r021 import clear_face
from .r035 import jpeg_surface_clear, panels as find_panels, opaque_patch, transcriptions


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
    complete=bool(complete and not mask and jpeg_panel_clear(data,rows,frame,explained))
    panel=WarningPanel(source=ref(frame),complete=complete,readings=readings)
    return WarningPage(source=ref(frame) if frames else src,package=True,complete=complete,panels=[panel],
                       basis="完整单框包装及可见文案已核查。" if complete else "可见包装文案已定位，完整性未确认。")



def carton_practice_warning(data, material, rows, page):
    from .b001_extract import pixels
    from statistics import median
    from .id_geometry import contains, frames
    from .r007 import carton_top, taped_carton
    lines = list(lines_by_row(page))
    if any(re.search("说明卡|附件|证书", "".join(text.split())) for text, _ in lines):
        return None
    marked = [box for text, box in lines if "".join(text.split()) == "仅供练习使用"]
    if len(marked) != 1:
        return None
    width, height = page["width"], page["height"]
    l,t,r,b = pixels(marked[0],width,height)
    closed = frames(rows,[l,t,r,b])
    faces = []
    for face in closed:
        rim = carton_top(rows,face)
        if rim and taped_carton(rows,face,rim):
            faces.append(face)
    if len(faces)!=1:
        return None
    face=faces[0]
    if any(other!=face and contains(face,other) for other in closed):
        return None
    x0,y0,x1,y1=face
    block=max(8,(x1-x0)//32)
    for y in (t-5,b+5):
        if not y0<y<y1:
            return None
        levels=[median(rows[y][x:x+block]) for x in range(x0+block,x1-2*block,block)]
        if len(levels)<8:
            return None
        slope=(levels[-1]-levels[0])/(len(levels)-1)
        if any(abs(v-levels[0]-i*slope)>=1.5 for i,v in enumerate(levels)):
            return None
    matched=0
    for pad in (max(4,(b-t)//3),max(8,(b-t)//2),max(12,b-t)):
        region=[max(x0+2,l-pad),max(y0+2,t-pad),min(x1-2,r+pad),min(y1-2,b+pad)]
        local=list(lines_by_row(recognize(data,material,region)))
        if len(local)==1 and "".join(local[0][0].split())=="仅供练习使用":
            matched+=1
    if matched<2:
        return None
    source={k:material[k] for k in ("material_id","page_index")}
    surface=dict(source,bbox=normalize(face,width,height))
    reading=Reading(source=dict(source,bbox=marked[0]),text="仅供练习使用")
    panel=WarningPanel(source=surface,complete=False,readings=[reading])
    return WarningPage(source=surface,package=True,complete=False,panels=[panel],
                       basis="已定位封箱纸箱表面，并复核其上完整的练习警示。")

def graphic_package_warnings(data, material, rows, page, log):
    """Read corroborated lines on a single clean uncropped graphic packaging card."""
    from .b001_extract import pixels
    from .f04_geometry import graphic_package_face
    if material.get("media_type") != "image/jpeg":
        return None
    card = graphic_package_face(data, rows)
    if not card:
        return None
    width, height = page["width"], page["height"]
    lines = [(raw, pixels(box, width, height)) for raw, box in lines_by_row(page)]
    if not lines or any(not encloses(card, box) for _, box in lines):
        return None
    joined = ["".join(raw.split()) for raw, _ in lines]
    if any(re.search(r"说明卡|说明书|附件|附签|证明|证书|合格证|样例|示例|草稿|作废|背面|侧面|局部|裁切", s) for s in joined):
        return None
    l, t, r, b = card
    readings = []
    all_confirmed = True
    for raw, box in lines:
        pad = max(12, round((box[3] - box[1]) * 0.7))
        region = [max(l + 4, box[0] - pad), max(t + 4, box[1] - pad),
                  min(r - 4, box[2] + pad), min(b - 4, box[3] + pad)]
        crop = recognize(data, material, region)
        local_texts = ["".join(s.split()) for s, _ in lines_by_row(crop)]
        norm_raw = "".join(raw.split())
        if len(local_texts) == 1 and local_texts[0] == norm_raw:
            readings.append(Reading(source=dict(material_id=material["material_id"],
                                                page_index=material["page_index"],
                                                bbox=normalize(box, width, height)),
                                    text=norm_raw))
        elif len(local_texts) == 1 and len(norm_raw) >= 4:
            # Accept single-character OCR radical jitter on non-warning product titles/tips
            # only if both reads share >= 75% characters and neither resembles a required warning.
            common = sum(ch in local_texts[0] for ch in norm_raw)
            if common >= 0.75 * max(len(norm_raw), len(local_texts[0])) and not re.search(r"练习|充电|倒置|室内|室外", norm_raw + local_texts[0]):
                readings.append(Reading(source=dict(material_id=material["material_id"],
                                                    page_index=material["page_index"],
                                                    bbox=normalize(box, width, height)),
                                        text=local_texts[0]))
            else:
                all_confirmed = False
        else:
            all_confirmed = False
    if not readings:
        return None
    source = dict(material_id=material["material_id"], page_index=material["page_index"],
                  bbox=normalize(card, width, height))
    log["graphic_card_px"] = list(card)
    panel = WarningPanel(source=source, complete=all_confirmed, readings=readings)
    return WarningPage(source=source, package=True, complete=all_confirmed, panels=[panel],
                       basis="完整平面包装卡面及可见文案已局部复读核查。" if all_confirmed else "平面包装卡面部分文案已核查。")


def inspect_page(data, material, log, *, practice=False, decoded=None):
    src = {k: material[k] for k in ("material_id","page_index")}
    def unknown(reason):
        return WarningPage(source=src, package=False, complete=False, panels=[], basis=reason)
    if material["role"] != "package_photos":
        return unknown("材料角色不属于包装图。")
    if decoded is None:
        ocr = recognize(data, material)
        rows = pixel_rows(ocr)
    else:
        ocr, rows = decoded
    log["ocr"]=ocr
    heads = ["".join(s.split()).upper() for s,_ in lines_by_row(ocr)]
    if not any(TITLE.fullmatch(s) for s in heads):
        if practice:
            evidence=carton_practice_warning(data,material,rows,ocr)
            if evidence is not None:
                return evidence
        evidence=graphic_package_warnings(data,material,rows,ocr,log)
        if evidence is not None:
            return evidence
        return unknown("未能从图像确认包装载体。")
    panels = []
    width,height=ocr["width"],ocr["height"]
    def ref(box):
        return dict(src,bbox=normalize(box,width,height))
    first=transcriptions(ocr)
    frames=[]
    faces=set()
    log["panels"]=[]
    jpeg=material["media_type"]=="image/jpeg"
    for frame,(face,shade) in find_panels(rows,jpeg=jpeg):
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
            if (patch and patch[1]<band[3] and band[1]<patch[3]) or not jpeg_panel_clear(data,rows,band,boxes):
                complete=False
                continue
            readings.append(Reading(source=ref(box),text=text))
        complete=bool(complete and not local and jpeg_panel_clear(data,rows,frame,ink))
        panels.append(WarningPanel(source=ref(frame),complete=complete,readings=readings))
        log["panels"].append(dict(frame_px=frame,patch_px=patch,crop=crop,complete=complete))
    if not faces:
        return flat_page(data,material,ocr,rows,log,src)
    if len(faces)!=1:
        return unknown("未能核实单一包装面的边界。")
    *face,shade=faces.pop()
    face_ok=clear_face(rows,face,shade,frames) or (jpeg and jpeg_surface_clear(data,rows,face,shade,frames))
    complete=all(p.complete for p in panels) and face_ok
    return WarningPage(source=ref(face),package=True,complete=complete,panels=panels,
                       basis="完整包装面及文字区域已核查。" if complete else "包装有遮挡、未确认文字或未解释的墨迹。")

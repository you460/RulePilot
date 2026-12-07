"""Read product identifiers and directed certificate rows without task values."""
import re
import subprocess

from app.rules.f02_identity import IdentityPage
from . import r007, r010
from .f01_views import parse
from .b001_extract import ExtractionFailure, compact, encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .certificate_pages import PAGE_AND_TOTAL, certificate_title
from .r021 import clear_face
from .r035 import opaque_patch, panels
from .r050 import alphabet, decode, ink, ink_box, runs, signature, trim, word_boxes


def jpeg_clear_face(rows, face, shade, ignored, edge_shade=None):
    """Keep blank areas exact outside JPEG blocks touching verified features."""
    left, top, right, bottom = face
    lo, hi = (shade, shade) if edge_shade is None else sorted((shade, edge_shade))
    for y in range(top + 2, bottom - 2):
        line = bytearray(rows[y][left:right])
        for x0, y0, x1, y1 in ignored:
            # Preserve the original four-pixel OCR margin. In the remainder
            # of each intersecting 8x8 block allow only bounded residuals.
            if not (y0 - 4) // 8 <= y // 8 <= (y1 + 3) // 8:
                continue
            low = max(left, ((x0 - 4) // 8) * 8)
            high = min(right, ((x1 + 3) // 8 + 1) * 8)
            if low >= high:
                continue
            if y0 - 4 <= y < y1 + 4:
                start, end = max(left, x0-4), min(right, x1+4)
                if start < end:
                    line[start-left:end-left] = bytes([shade]) * (end-start)
            band = line[low-left:high-left]
            if min(band) < lo - 12 or max(band) > hi + 12:
                return False
            line[low-left:high-left] = bytes([shade]) * (high-low)
        if line.count(shade) != len(line):
            return False
    return True


def groups(rows, frame):
    l,t,r,b=frame
    inner=[l+4,t+4,r-4,b-4]
    ink=ink_box(rows,inner)
    if not ink:
        return []
    x0,y0,x1,y1=ink
    spans=runs(any(row[x]<145 for row in rows[y0:y1]) for x in range(x0,x1))
    blocks=[]
    for a,end in spans:
        a,end=x0+a,x0+end
        if not blocks or a-blocks[-1][2] > (y1-y0)*1.1:
            blocks.append([a,y0,end,y1])
        else:
            blocks[-1][2]=end
    return [ink_box(rows,box) for box in blocks]


def inspect_bound_identity(rule, data, material, log):
    from .f02_card import card

    page = recognize(data, material)
    page_rows = (page, pixel_rows(page))
    original = inspect_page(data, material, log, page_rows=page_rows)
    if original.complete:
        return original
    record = card(rule, data, material, log, page_rows=page_rows)
    if record is not None:
        return record
    if rule == "R009":
        from .r009_serial import inspect_serial as reader
    else:
        from .r011_document import read_document
        from .r011_proof import inspect_page as reader
        if material["role"] == "certificate_pages":
            doc = read_document(data, material, log, page_rows=page_rows)
            if doc is not None:
                return doc
    return reader(data, material, log, page_rows=page_rows) or original


def inspect_page(data,material,log,*,page_rows=None):
    src={k:material[k] for k in ("material_id","page_index")}
    if page_rows is None:
        page=recognize(data,material)
        rows=pixel_rows(page)
    else:
        page,rows=page_rows
    w,h=page["width"],page["height"]
    lines=[(raw,pixels(box,w,h)) for raw,box in lines_by_row(page)]
    jpeg=material["media_type"]=="image/jpeg"
    frames=list(panels(rows,jpeg=jpeg))
    log.update(ocr=page,crops=[],glyph_reads=[])
    regions=[]
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    def finish(kind,basis,**fields):
        return IdentityPage(source=src,kind=kind,basis=basis,sha256=log["sha256"],regions=regions,**fields)
    if not frames or len({tuple(face) for _,(face,_) in frames})!=1:
        return finish("unknown","未定位同一物件上的独立记录栏。")
    face,shade=frames[0][1]
    primary=word_boxes(page)
    outside=[(raw,box) for raw,box in lines if encloses(face,box) and not any(encloses(f,box) for f,_ in frames)]
    titles=[(compact(raw),box) for raw,box in outside]
    role=material["role"]
    def crop(box):
        l,t,r,b=box
        pad=max(7,(b-t)//2)
        region=[max(0,l-pad),max(0,t-pad),min(w,r+pad),min(h,b+pad)]
        reading=recognize(data,material,region)
        log["crops"].append(dict(region_px=region,ocr=reading))
        return word_boxes(reading,region)
    def text_at(words,box):
        l,t,r,b=box
        return "".join(v for _,v in sorted((bb[0],v) for v,bb in words
                      if l-3 <= (bb[0]+bb[2])/2 <= r+3 and t-(b-t)/2 <= (bb[1]+bb[3])/2 <= b+(b-t)/2))
    def identifier(box):
        local=crop(box)
        try:
            value=decode(rows,box,[primary,local],log["glyph_reads"])
        except (OSError,subprocess.SubprocessError) as exc:
            raise ExtractionFailure("glyph_reader_failed",material) from exc
        read=log["glyph_reads"][-1]
        template=read["template"]
        sensitive=set("0Oo1IilL")
        if not (sensitive & set(template+(value or ""))):
            return value
        # A generic OCR/template preference is insufficient for these glyphs.
        # Accept only an exact reference signature with one character identity.
        # The accepted renderings are deliberately limited to the local alphabet.
        raster=ink(rows,box)
        spans=runs(any(line[x] for line in raster) for x in range(len(raster[0])))
        if any(v-u>.34*len(raster) for (_,u),(v,_) in zip(spans,spans[1:])):
            return None
        read["glyph_boxes_px"]=[[box[0]+a,box[1],box[0]+b,box[3]] for a,b in spans]
        chars=[]
        matches=[]
        exact_ok=True
        for (a,b),best in zip(spans,template,strict=True):
            aspect,shape=signature(trim([row[a:b] for row in raster]))
            exact={ch for ch,ratio,mask in alphabet() if ratio==aspect and mask==shape}
            matches.append(sorted(exact))
            allowed={c.lower() for c in exact} if role!="product_photos" else exact
            v=value[len(chars)] if value and len(value)==len(template) else None
            if best in sensitive or v in sensitive or value is None:
                if len(allowed)!=1 or (v and (v.lower() if role!="product_photos" else v) not in allowed):
                    exact_ok=False
                    break
                chars.append(v or (best if best in exact else sorted(exact)[0]))
            else:
                chars.append(v)
        read["exact_matches"]=matches
        if exact_ok:
            return "".join(chars)
        if jpeg and value and len(value)==len(spans) and all(score<.15 and margin>.12 for _,score,margin in read["scores"]):
            return value
        if jpeg and len(spans)>=2:
            # On JPEG, single-pixel edge flips break bit-exact mask equality.
            # Calibrate the font family using non-confusable anchor glyphs on the same line,
            # then require the sensitive glyph to win decisively in every matching family.
            from .f02_card import CONFUSABLE, scores as glyph_scores
            gboxes=read["glyph_boxes_px"]
            ranked=[glyph_scores(rows,gb) for gb in gboxes]
            anchor_fits=[]
            resolved=[]
            pending={}
            for idx,(gb,d) in enumerate(zip(gboxes,ranked)):
                best_c=min(d,key=lambda c:min(d[c]))
                grp=next((g for g in CONFUSABLE if best_c in g),None)
                if grp:
                    pending[idx]=grp
                    resolved.append(None)
                else:
                    if min(d[best_c])>0.22 or len(d[best_c])!=6:
                        return None
                    resolved.append(best_c)
                    anchor_fits.append(d[best_c])
            if anchor_fits and pending:
                fit=[sum(a[k] for a in anchor_fits)/len(anchor_fits) for k in range(6)]
                families=[k for k in range(6) if fit[k]<=min(fit)+0.015]
                ok_all=True
                for idx,grp in pending.items():
                    d=ranked[idx]
                    if any(len(d.get(c,()))!=6 for c in grp):
                        ok_all=False
                        break
                    choices=set()
                    for k in families:
                        alts={}
                        for c in grp:
                            key=c if role=="product_photos" else c.casefold()
                            alts[key]=min(alts.get(key,1.0),d[c][k])
                        first,second=sorted(alts,key=alts.get)[:2]
                        if alts[first]>0.20 or alts[second]-alts[first]<0.018:
                            ok_all=False
                            break
                        choices.add(first)
                    if not ok_all or len(choices)!=1:
                        ok_all=False
                        break
                    ident=choices.pop()
                    resolved[idx]=ident.upper() if role!="product_photos" else ident
                if ok_all and all(resolved):
                    read["font_calibrated"]={"families":families,"value":"".join(resolved)}
                    return "".join(resolved)
        return None
    product=[(m[1],box) for raw,box in outside if (m:=re.fullmatch(r"PRODUCT\s+([A-Za-z0-9-]+)",raw.strip()))]
    package=[box for title,box in titles if title.upper()=="OUTERPACKAGE" or title=="外包装"]
    cert=[box for title,box in titles if certificate_title(title)]
    if role=="certificate_pages" and len(cert)==1:
        numbers=[(tuple(map(int,m.groups())),box) for title,box in titles if (m:=PAGE_AND_TOTAL.fullmatch(title))]
        legends=[(title.upper(),box) for title,box in titles if title.upper() in ("OLDTONEWREPLACEMENT","MODELLIST","CATALOGOFMODELS")]
        if len(numbers)!=1 or len(legends)!=1:
            regions.extend(ref(box) for _,box in outside)
            return finish("proof","证明页码、替代语义或清单标题未核实。")
        (number,total),page_box = numbers[0]
        pagination = dict(printed_page=number, printed_total=total)
        if (number,total) != (1,1):
            local = PAGE_AND_TOTAL.fullmatch(compact(text_at(crop(page_box),page_box)))
            if not local or tuple(map(int,local.groups())) != (number,total):
                regions.append(ref(page_box))
                return finish("proof","证明页脚的印刷页码未能复核。")
        if not 1 <= number <= total:
            regions.append(ref(page_box))
            return finish("proof","印刷页码超出同页标明的印刷总页数。", **pagination)
        legend,header=legends[0]
        used=[cert[0],page_box,header]
        regions.extend(ref(box) for box in used)
        pairs=[]
        known=[]
        for frame,_ in frames:
            regions.append(ref(frame))
            l,t,r,b=frame
            patch=opaque_patch(rows,[l+4,t+4,r-4,b-4])
            if patch:
                regions.append(ref(patch))
                return finish("proof","证明关系行有遮挡。")
            parts=groups(rows,frame)
            count=3 if legend=="OLDTONEWREPLACEMENT" else 2
            if len(parts)!=count:
                return finish("proof","证明关系行未分出唯一的端点或方向。")
            if count==3:
                middle=parts[1]
                if text_at(primary,middle).upper()!="TO" or text_at(crop(middle),middle).upper()!="TO":
                    return finish("proof","替代方向未能复读。")
            left,right=identifier(parts[0]),identifier(parts[-1])
            regions.extend(ref(box) for box in parts)
            if not left or not right:
                return finish("proof","型号端点字形无法核实。")
            known.append((left,right))
            if count==3:
                pairs.append((left,right))
        complete=(clear_face(rows,face,shade,[*used,*(f for f,_ in frames)])
                  and clear_face(rows,[0,0,w,h],255,[face]))
        if not complete and material["media_type"] == "image/jpeg":
            complete = (jpeg_clear_face(rows, face, shade, [*used, *(f for f, _ in frames)])
                        and jpeg_clear_face(rows, [0, 0, w, h], 255, [face], shade))
        return finish("proof",f"印刷页码 {number}/{total}，证明表头 {legend}，逐行读数 {known}，完整检查范围 {complete}。",
                      pairs=pairs,complete=complete,**pagination)
    is_product=role=="product_photos" and len(product)==1
    if not is_product and not (role=="package_photos" and len(package)==1):
        return finish("unknown","材料角色与可见物件标题未能绑定。")
    item,title=product[0] if is_product else (None,package[0])
    kind="product" if is_product else "package"
    regions.append(ref(title))
    if len(frames)!=1:
        return finish(kind,"字段栏未唯一定位。",item=item)
    frame=frames[0][0]
    regions.append(ref(frame))
    l,t,r,b=frame
    patch=opaque_patch(rows,[l+4,t+4,r-4,b-4])
    if patch:
        regions.append(ref(patch))
        return finish(kind,"字段栏被遮挡。",item=item)
    parts=groups(rows,frame)
    if not parts or len(parts)>2:
        return finish(kind,"字段或完整值区无法定位。",item=item)
    keybox=parts[0]
    names={text_at(primary,keybox),text_at(crop(keybox),keybox)}
    # Use the same field keys as R006, R007 and R010; compatible models or
    # administrative remarks never become the product's main model.
    def valid(name):
        if is_product:
            return parse(name)==("序列号","")
        single=r007.FIELD.fullmatch(name)
        paired=r010.KEY.fullmatch(name)
        return bool(single and not single[1] or paired and compact(paired[1])=="主型号" and not paired[2])
    if not any(valid(name) for name in names):
        return finish(kind,"目标字段名称未确认。",item=item)
    regions.append(ref(keybox))
    if len(parts)==1:
        clean=all(row[keybox[2]+2:r-4].count(255)==r-4-keybox[2]-2 for row in rows[t+4:b-4])
        if not clean and jpeg:
            clean=all(min(row[keybox[2]+4:r-5],default=255)>=242 for row in rows[t+5:b-5])
        return finish(kind,"完整值栏为空。" if clean else "值栏存在未解释像素。",blank=clean,complete=clean,item=item)
    regions.append(ref(parts[1]))
    value=identifier(parts[1])
    return finish(kind,f"物件 {item or '外包装'} 的定位字段读数 {value or '字形未确认'}。",
                  item=item,value=value,complete=value is not None)

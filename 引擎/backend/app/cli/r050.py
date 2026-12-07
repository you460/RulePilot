"""Inspect ruled dot matrices and arrow lists on certificate images."""
from collections import defaultdict
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import subprocess

from app.rules.b001_normalization import normalize_model, normalize_text
from app.rules.r050 import ComponentTable, Pair
from .b001_extract import ExtractionFailure, lines_by_row, normalize, pixel_rows, pixels, recognize
from .certificate_pages import certificate_title, printed_pairs
from .r026 import components, bounds, is_disk
from .r035 import jpeg_surface_clear, opaque_patch, panels
from .r021 import clear_face


def runs(bits):
    return [m.span() for m in re.finditer(b"\x01+",bytes(bits))]


def trim(rows):
    ys=[y for y,row in enumerate(rows) if 1 in row]
    if not ys:
        return []
    top,bottom=ys[0],ys[-1]+1
    left=min(rows[y].index(1) for y in ys)
    right=max(rows[y].rindex(1) for y in ys)+1
    return [r[left:right] for r in rows[top:bottom]]


def signature(rows):
    h,w=len(rows),len(rows[0])
    mask=0
    for y in range(24):
        line=rows[min(h-1,int((y+.5)*h/24))]
        for x in range(18):
            mask=(mask<<1)|line[min(w-1,int((x+.5)*w/18))]
    return w/h,mask


@lru_cache(maxsize=1)
def alphabet():
    exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    proc=subprocess.run([str(exe),"-NoProfile","-NonInteractive","-File",str(Path(__file__).with_name("r050_glyphs.ps1"))],
                        check=True,capture_output=True,timeout=40)
    templates=[]
    for entry in json.loads(proc.stdout):
        rows=trim([bytes(ch=="#" for ch in text) for text in entry["rows"]])
        templates.append((entry["symbol"],*signature(rows)))
    return templates


def ink(rows,box):
    l,t,r,b=box
    return [bytes(v<145 for v in line[l:r]) for line in rows[t:b]]


def ink_box(rows,box):
    l,t,r,b=box
    band=rows[t:b]
    ys=[i for i,row in enumerate(band) if min(row[l:r],default=255)<145]
    if not ys:
        return None
    xs=runs(any(row[x]<145 for row in band[ys[0]:ys[-1]+1]) for x in range(l,r))
    return [l+xs[0][0],t+ys[0],l+xs[-1][1],t+ys[-1]+1]


def decode(rows,box,reads,log):
    """Read separated glyphs independently of the declaration. Abstain on close fits."""
    actual=ink_box(rows,box)
    if not actual:
        return None
    l,t,r,b=actual
    raw=[]
    for words in reads:
        selected=sorted(((bb[0],v) for v,bb in words if l-2<=(bb[0]+bb[2])/2<=r+2
                         and t-(b-t)<= (bb[1]+bb[3])/2 <=b+(b-t)))
        raw.append("".join(v for _,v in selected))
    raster=ink(rows,actual)
    spans=runs(any(row[x] for row in raster) for x in range(r-l))
    letters=[]
    scores=[]
    rankings=[]
    for x,end in spans:
        glyph=trim([row[x:end] for row in raster])
        aspect,mask=signature(glyph)
        alternatives={}
        for char,ratio,template in alphabet():
            distance=(mask^template).bit_count()/(mask|template).bit_count()+.40*abs(math.log(aspect/ratio))
            alternatives[char]=min(alternatives.get(char,10),distance)
        rankings.append(alternatives)
        ordered=sorted(alternatives,key=alternatives.get)
        best,next_best=ordered[:2]
        scores.append([best,round(alternatives[best],3),round(alternatives[next_best]-alternatives[best],3)])
        letters.append(best)
    candidate="".join(letters)
    ocr=raw[0] if raw else ""
    confident=all((score<.30 and margin>.045) or (score<.36 and margin>.09) for _,score,margin in scores)
    agreement=ocr==candidate and all(score<.43 and margin>.012 for _,score,margin in scores)
    # No internal ID spaces are collapsed: require compact glyph spacing.
    compact=all(spans[i][0]-spans[i-1][1]<=.34*(b-t) for i in range(1,len(spans)))
    log.append(dict(box=actual,ocr=raw,template=candidate,scores=scores))
    if not compact:
        return None
    if raw.count(ocr)>=2 and len(ocr)==len(spans):
        if all(c in rank and rank[c]<.55 and rank[c]-min(rank.values())<.1
               and not any(d!=c and d in group and c in group and rank[d]<rank[c]+.012
                           for group in ("O0o","I1l") for d in group)
               for c,rank in zip(ocr,rankings)):
            return ocr
    return candidate if confident or agreement else None


def grid(rows):
    horizontal=defaultdict(list)
    for y,row in enumerate(rows):
        for m in re.finditer(rb"([\x00-\xac])\1{39,}",row,re.DOTALL):
            horizontal[m.start(),m.end(),m[1][0]].append(y)
    grids=[]
    for (left,right,color),ys in horizontal.items():
        present=set(ys)
        bands=runs(y in present for y in range(ys[0],ys[-1]+1))
        yy=[(ys[0]+a,ys[0]+b) for a,b in bands]
        if len(yy)<3 or min(c[0]-a[1] for a,c in zip(yy,yy[1:]))<14:
            continue
        top,bottom=yy[0][0],yy[-1][1]
        xx=[(left+a,left+b) for a,b in runs(all(row[x]==color for row in rows[top:bottom]) for x in range(left,right))]
        if len(xx)>=3 and xx[0][0]==left and xx[-1][1]==right and min(c[0]-a[1] for a,c in zip(xx,xx[1:]))>=14:
            grids.append((xx,yy))
    return grids


def resampled_grid(rows):
    """Find solid rectangular rulings even when interpolation changes their grey levels."""
    groups={}
    for y,row in enumerate(rows):
        for m in re.finditer(rb"[\x00-\xa8]{40,}",row):
            left,right=m.span()
            key=next(((l,r) for l,r in groups if abs(l-left)<=2 and abs(r-right)<=2), (left,right))
            groups.setdefault(key,[]).append(y)
    grids=[]
    for (left,right),ys in groups.items():
        present=set(ys)
        yy=[(ys[0]+a,ys[0]+b) for a,b in runs(y in present for y in range(ys[0],ys[-1]+1))]
        if len(yy)<3 or any(b-a>8 for a,b in yy) or min(c[0]-a[1] for a,c in zip(yy,yy[1:]))<14:
            continue
        top,bottom=yy[0][0],yy[-1][1]
        x0,x1=max(0,left-2),min(len(rows[0]),right+2)
        xx=[(x0+a,x0+b) for a,b in runs(all(row[x]<=168 for row in rows[top:bottom]) for x in range(x0,x1))]
        if (len(xx)>=3 and abs(xx[0][0]-left)<=2 and abs(xx[-1][1]-right)<=2
                and all(b-a<=8 for a,b in xx) and min(c[0]-a[1] for a,c in zip(xx,xx[1:]))>=14):
            grids.append((xx,yy))
    return grids


def ruling_interior(rows,box):
    """Exclude a two-pixel grid fringe only when each edge is uniform along its length."""
    l,t,r,b=box
    if min(r-l,b-t)<20:
        return box
    for y in (t,t+1,b-2,b-1):
        edge=rows[y][l+3:r-3]
        if max(edge)-min(edge)>6:
            return box
    for x in (l,l+1,r-2,r-1):
        edge=[row[x] for row in rows[t+3:b-3]]
        if max(edge)-min(edge)>6:
            return box
    return [l+2,t+2,r-2,b-2]


def verified_matrix_lines(data,material,lines,w,h,grid_top):
    result=[]
    for text,box in lines:
        if (box[3]>=grid_top or "组件编号为行" not in text or "型号为列" not in text
                or "一条对应记录" not in text or "表示一条对应记录" in text):
            result.append((text,box))
            continue
        pad=max(4,round((box[3]-box[1])*.55))
        region=[max(0,box[0]-pad),max(0,box[1]-pad),min(w,box[2]+pad),min(h,box[3]+pad)]
        reads=["".join(s.split()) for s,_ in lines_by_row(recognize(data,material,region))]
        exact=[s for s in reads if "组件编号为行" in s and "型号为列" in s
               and any(word in s and word[:2] in text for word in ("实心点表示一条对应记录","黑点表示一条对应记录"))]
        result.append((exact[0] if len(exact)==1 else text,box))
    return result


def sampled_disk(spans,box):
    """Compare occupied pixel centres with a filled circle fitted to the observed area."""
    l,t,r,b=box
    if min(r-l,b-t)<6 or abs((r-l)-(b-t))>1 or len(spans)!=b-t:
        return False
    count=sum(end-start for _,start,end in spans)
    radius_sq=count/math.pi
    cx=sum((start+end)/2*(end-start) for _,start,end in spans)/count
    cy=sum((y+.5)*(end-start) for y,start,end in spans)/count
    if abs(cx-(l+r)/2)>.6 or abs(cy-(t+b)/2)>.6:
        return False
    disagreement=0
    for y,start,end in spans:
        half=math.sqrt(max(0,radius_sq-(y+.5-cy)**2))
        lo=math.ceil(cx-half-.5)
        hi=math.floor(cx+half-.5)+1
        disagreement+=abs(start-lo)+abs(end-hi)
    return disagreement<=.055*count


def confirmed_resampled_dot(rows,box,*,jpeg=False):
    """Check that the dark core and antialiased contour describe the same isolated disk."""
    l,t,r,b=box
    area=[row[l:r] for row in rows[t:b]]
    shade=area[0][0]
    if shade<215:
        return False
    outlines=[]
    for level in (80,176):
        blobs=components(area,re.compile(b"[\x00-"+bytes([level])+b"]+"))
        if len(blobs)!=1:
            return False
        bounds_px=bounds(blobs[0])
        if not (is_disk(blobs[0],bounds_px) or sampled_disk(blobs[0],bounds_px)):
            return False
        outlines.append(bounds_px)
    if max(abs(x-y) for x,y in zip(*outlines))>2:
        return False
    x0,y0,x1,y1=outlines[-1]
    if min(x0,y0,r-l-x1,b-t-y1)<3:
        return False
    tol=12 if jpeg else 0
    for y,row in enumerate(area):
        outside=row[:x0-2]+row[x1+2:] if y0-2<=y<y1+2 else row
        if tol:
            if any(abs(v-shade)>tol for v in outside):
                return False
        elif outside.count(shade)!=len(outside):
            return False
    return True


def cell_state(rows,box,*,jpeg=False):
    l,t,r,b=box
    area=[row[l:r] for row in rows[t:b]]
    shade=area[0][0]
    if shade<215:
        return None
    if all(row.count(shade)==len(row) for row in area):
        return False
    if jpeg and all(min(row)>=max(215,shade-10) and max(row)<=min(255,shade+10) for row in area):
        return False
    dark=components(area,re.compile(rb"[\x00-\x78]+"))
    if len(dark)!=1 or not is_disk(dark[0],bounds(dark[0])):
        return None
    x0,y0,x1,y1=bounds(dark[0])
    if min(x0,y0,len(area[0])-x1,len(area)-y1)<2:
        return None
    tol=12 if jpeg else 0
    for y,row in enumerate(area):
        rest=row[:max(0,x0-1)]+row[x1+1:] if y0-1<=y<=y1 else row
        if tol:
            if any(abs(v-shade)>tol for v in rest):
                return None
        elif rest.count(shade)!=len(rest):
            return None
    return True



def word_boxes(ocr,region=None):
    result=[]
    for line in ocr["lines"]:
        for token in line["words"]:
            x,y,w,h=token["rect"]
            if region:
                sx=(region[2]-region[0])/ocr["width"]
                sy=(region[3]-region[1])/ocr["height"]
                result.append((token["text"],[round(region[0]+v*sx) if i%2==0 else round(region[1]+v*sy)
                                             for i,v in enumerate((x,y,x+w,y+h))]))
            else:
                result.append((token["text"],[x,y,x+w,y+h]))
    return result


def arrow(rows,box):
    raster=trim(ink(rows,box))
    if not raster:
        return False
    h,w=len(raster),len(raster[0])
    if not (6<=h and 1.15*h<=w<=3*h):
        return False
    spine=[y for y,line in enumerate(raster) if sum(line)>=w*.87]
    if not spine or min(spine)<.27*h or max(spine)>.73*h:
        return False
    endpoints=[]
    for line in raster:
        if 1 not in line:
            return False
        endpoints.append(line.rindex(1))
    return (.45*w<endpoints[0]<.90*w and .45*w<endpoints[-1]<.90*w
            and max(endpoints)>=w-2 and abs(endpoints[0]-endpoints[-1])<=.20*w
            and all(sum(raster[i])<=.5*w for i in (0,h-1)))


def inspect_page(data,material,log):
    src={k:material[k] for k in ("material_id","page_index")}
    def unknown(layout):
        return ComponentTable(source=src,identified=False,complete=False,layout=layout,cells=[])
    if material["role"]!="certificate_pages":
        return unknown("非证明材料")
    ocr=recognize(data,material)
    rows=pixel_rows(ocr)
    w,h=ocr["width"],ocr["height"]
    log.update(ocr=ocr,reads=[],crops=[])
    lines=[("".join(raw.split()),pixels(box,w,h)) for raw,box in lines_by_row(ocr)]
    if not any(certificate_title(s) for s,_ in lines):
        return unknown("证明标题未确认")
    page_labels=printed_pairs(lines)
    pagination=dict(printed_page=page_labels[0][0],printed_total=page_labels[0][1]) if len(page_labels)==1 else {}
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    primary=word_boxes(ocr)
    def crop(box):
        reading=recognize(data,material,box)
        log["crops"].append(dict(box=box,ocr=reading))
        return word_boxes(reading,box)
    try:
        alphabet()
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise ExtractionFailure("glyph_reader_failed",material) from exc
    def header(box,reads):
        patch=opaque_patch(rows,box)
        if patch:
            log["reads"].append(dict(box=box,occlusion_px=patch))
            return None,ref(patch)
        value=decode(rows,box,reads,log["reads"])
        if value is None and interpolated and grids:
            ink_bounds=ink_box(rows,box)
            if ink_bounds:
                l,t,r,b=ink_bounds
                pad=max(5,(b-t)//2)
                region=[max(0,l-pad),max(0,t-pad),min(w,r+pad),min(h,b+pad)]
                local=crop(region)
                value=decode(rows,box,[local,*reads],log["reads"])
                samples=log["reads"][-1]["ocr"]
                if not samples[0] or any(read and read!=value for read in samples):
                    value=None
        if value and not re.search(r"[A-Za-z0-9]",value):
            value=None
        return value,ref(ink_box(rows,box) or box)
    jpeg=material["media_type"]=="image/jpeg"
    grids=grid(rows)
    interpolated=not grids
    if interpolated:
        grids=resampled_grid(rows)
        if len(grids)==1:
            lines=verified_matrix_lines(data,material,lines,w,h,grids[0][1][0][0])
    if grids:
        if len(grids)!=1 or not any("组件编号为行" in s and "型号为列" in s and any(x in s for x in ("黑点表示一条对应记录","实心点表示一条对应记录")) for s,_ in lines):
            return unknown("矩阵轴或点标图例未确认")
        xs,ys=grids[0]
        left,top,right,bottom=xs[0][0],ys[0][0],xs[-1][1],ys[-1][1]
        log.update(vertical_px=xs,horizontal_px=ys)
        # Keep literal legend readings on this source page, outside the matrix.
        legend = []
        for text, box in lines:
            if box[3] <= top or box[1] >= bottom:
                for clause in re.split(r"[。，,；;！!]", text):
                    match = re.fullmatch(r"(?:图例[:：])?(黑点|实心点|空白)表示(.+)", clause)
                    if match:
                        symbol, wording = match.groups()
                        legend.append(dict(symbol=symbol, wording=wording, bbox=normalize(box,w,h)))
                    elif re.match(r"(?:图例[:：])?(黑点|实心点|空白)",clause):
                        symbol = re.match(r"(?:图例[:：])?(黑点|实心点|空白)",clause)[1]
                        legend.append(dict(symbol=symbol, wording=None, bbox=normalize(box,w,h)))
        log["matrix_legend"] = legend
        log["covered_matrix_cells"] = []
        rh=ys[1][0]-ys[0][1]
        band_top=max(0,top-rh//2)
        bands=runs(min(line[left:right])<145 for line in rows[band_top:top])
        if not bands or bands[-1][1]>=top-band_top:
            return unknown("列标题位置未确认")
        a,b=bands[-1]
        header_area=[left,max(0,band_top+a-4),right,min(top,band_top+b+4)]
        col_reads=[primary,crop(header_area)]
        row_right=left
        while row_right>0 and all(row[row_right-1]<180 for row in rows[top:bottom]):
            row_right-=1
        x0=max(0,row_right-(xs[1][0]-xs[0][1])//2)
        vertical_border=[x for x in range(x0,row_right) if all(row[x]<180 for row in rows[top:bottom])]
        if vertical_border:
            x0=vertical_border[-1]+1
        if row_right-x0<4:
            return unknown("行标题区域不足以定位。")
        row_area=[x0,top,row_right,bottom]
        row_reads=[primary,crop(row_area)]
        cols=[header([a[1],header_area[1],b[0],header_area[3]],col_reads) for a,b in zip(xs,xs[1:])]
        ids=[header([x0,a[1],row_right,b[0]],row_reads) for a,b in zip(ys,ys[1:])]
        complete=(any("完整组件对应矩阵" in s for s,_ in lines)
                  and any("空白表示无记录" in s for s,_ in lines)
                  and all(v for v,_ in cols+ids))
        unique_axes=(complete and len({normalize_text(k) for k,_ in ids})==len(ids)
                     and len({normalize_model(k) for k,_ in cols})==len(cols))
        cells=[]
        for i,(ya,yb) in enumerate(zip(ys,ys[1:])):
            for j,(xa,xb) in enumerate(zip(xs,xs[1:])):
                box=[xa[1],ya[1],xb[0],yb[0]]
                interior=ruling_interior(rows,box) if interpolated else box
                state=cell_state(rows,interior,jpeg=jpeg)
                if state is None and (interpolated or jpeg) and confirmed_resampled_dot(rows,interior,jpeg=jpeg):
                    state=True
                l,t,r,b=interior
                shade=rows[t][l]
                if state is None and 128<=shade<=205 and all(row[l:r].count(shade)==r-l for row in rows[t:b]):
                    log["covered_matrix_cells"].append([i+1,j+1])
                complete=complete and state is not None
                cells.append(Pair(row=i+1,column=j+1,cell=ref(box),component=ids[i][0],component_source=ids[i][1],
                                  model=cols[j][0],model_source=cols[j][1],marked=state))
        return ComponentTable(source=ref([left,top,right,bottom]),identified=True,complete=bool(complete),
                              layout="行组件、列型号的点标矩阵",complete_axes=bool(unique_axes),cells=cells,**pagination)

    frames=list(panels(rows,jpeg=jpeg))
    if len(frames)!=1:
        return unknown("未定位唯一完整箭头表")
    frame,(face,shade)=frames[0]
    l,t,r,b=frame
    inside=[l+4,t+4,r-4,b-4]
    reads=[primary,crop(frame)]
    left,top,right,bottom=inside
    bands=runs(min(row[left:right])<215 for row in rows[top:bottom])
    cells=[]
    log["arrows_px"]=[]
    complete=bool(bands)
    for i,(a,end) in enumerate(bands,1):
        y0,y1=top+a,top+end
        columns=runs(any(row[x]<145 for row in rows[y0:y1]) for x in range(left,right))
        arrows=[(left+u,left+v) for u,v in columns if arrow(rows,[left+u,y0,left+v,y1])]
        if len(arrows)!=1:
            complete=False
            continue
        a0,a1=arrows[0]
        log["arrows_px"].append([a0,y0,a1,y1])
        if a0<=left or a1>=right:
            complete=False
            continue
        k,kr=header([left,y0,a0,y1],reads)
        v,vr=header([a1,y0,right,y1],reads)
        if v is None and not opaque_patch(rows,[a1,y0,right,y1]) and ink_box(rows,[a1,y0,right,y1]):
            region=[left,max(top,y0-(y1-y0)//2),right,min(bottom,y1+(y1-y0)//2)]
            v,vr=header([a1,y0,right,y1],[*reads,crop(region)])
        cells.append(Pair(row=i,column=2,cell=ref([left,y0,right,y1]),component=k,component_source=kr,
                          model=v,model_source=vr,marked=True))
        complete=complete and bool(k and v)
    admin=[box for s,box in lines if re.fullmatch(r"运输记录[0-9]+批次备注[A-Za-z0-9]+",s)]
    face_ok=clear_face(rows,face,shade,[frame,*admin]) or (jpeg and jpeg_surface_clear(data,rows,face,shade,[frame,*admin]))
    complete=complete and face_ok
    return ComponentTable(source=ref(frame),identified=bool(cells),complete=bool(complete),layout="左侧组件 ID → 右侧型号",cells=cells,**pagination)

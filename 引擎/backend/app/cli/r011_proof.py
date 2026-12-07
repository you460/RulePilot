"""Read old-model labels and fully visible directed replacement records."""
import re
from collections import Counter

from app.rules.f02_identity import IdentityPage
from .b001_extract import compact, encloses, lines_by_row, normalize, pixel_rows, pixels, recognize
from .b001_surface import _ruled_layers
from .f02_card import read_symbols
from .r007 import PACKAGE_TITLE
from .r007_print import value_crop
from .r035 import opaque_patch
from .r041 import glyphs
from .r050 import ink_box, runs, word_boxes


PROOF_TITLES = {"型号替代证明", "型号替换证明", "证明文件", "替代关系证明", "替代证明",
                "型号变更证明", "产品型号替代证明"}
RELATIONS = {"替代关系", "型号替代关系", "替换关系", "型号替换关系"}
CATALOG = {"型号目录", "收录型号", "型号清单", "型号列表"}
MODEL = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
PAGE_COUNT = re.compile(r"(?:第(\d{1,4})页[/／，,]?共(\d{1,4})页|"
                        r"页码[:：](\d{1,4})[/／](\d{1,4})|第(\d{1,4})[/／](\d{1,4})页)")


def direction(rows, box):
    """Require a shaft and two converging arms on each asserted arrowhead."""
    x,y,r,b = box
    height,width = b-y,r-x
    if height<6 or not 1.1*height<=width<=5*height:
        return
    lines=[runs(v<145 for v in line[x:r]) for line in rows[y:b]]
    shaft=[i for i,spans in enumerate(lines) if len(spans)==1 and spans[0][1]-spans[0][0]>=.85*width]
    if (not shaft or shaft!=list(range(shaft[0],shaft[-1]+1))
            or shaft[0]<.22*height or shaft[-1]>.78*height or len(shaft)>.4*height):
        return
    ends=[]
    for upper in (lines[:shaft[0]],list(reversed(lines[shaft[-1]+1:]))):
        if not upper or any(not a or len(a)>2 for a in upper):
            return
        tips=set()
        for side in ("left","right"):
            # Express both heads in right-pointing coordinates.
            extent=[[(a,b) if side=="right" else (width-b,width-a) for a,b in line] for line in upper]
            arm=[[z for z in parts if z[0]>=.40*width] for parts in extent]
            if all(len(part)==1 for part in arm):
                points=[part[0] for part in arm]
                if (all(b-a<=.43*width for a,b in points)
                        and points[-1][1]-points[0][1]>=max(2,.06*width)
                        and all(v[1]+1>=u[1] for u,v in zip(points,points[1:]))):
                    tips.add(side)
        if not tips or any(len(line)!=len(tips) for line in upper):
            return
        ends.append(tips)
    if ends[0]==ends[1]:
        return {frozenset({"left"}):"←",frozenset({"right"}):"→",
                frozenset({"left","right"}):"↔"}[frozenset(ends[0])]


def endpoint(rows, parts, views, band, log):
    if not parts or len(parts)>64:
        return
    first,last=parts[0][0],parts[-1][2]
    top,bottom=band[1],band[3]
    candidates=[]
    for words in views:
        selected=sorted((bb[0],s) for s,bb in words if first-2<=(bb[0]+bb[2])/2<=last+2
                        and min(bb[3],bottom)-max(bb[1],top)>.3*min(bb[3]-bb[1],bottom-top))
        candidates.append("".join(s for _,s in selected))
    # Touching identical letters or digits sometimes form one projection span.
    # Split only an exactly repeating print whose two OCR readings agree.
    if len(candidates[0])!=len(parts) and candidates[0]==candidates[1]:
        missing=len(candidates[0])-len(parts)
        if 1<=missing<=3:
            copies=missing+1
            possibilities=[]
            for i,(x,y,r,b) in enumerate(parts):
                if (len(set(candidates[0][i:i+copies]))!=1 or (r-x)%copies
                        or not candidates[0][i:i+copies].isalnum()):
                    continue
                width=(r-x)//copies
                if width<2 or any(bytes(n<145 for n in row[x:x+width])*copies!=bytes(n<145 for n in row[x:r])
                                  for row in rows[y:b]):
                    continue
                possibilities.append((i,[[x+j*width,y,x+(j+1)*width,b] for j in range(copies)]))
            if len(possibilities)==1:
                i,split=possibilities[0]
                parts=parts[:i]+split+parts[i+1:]
    value=read_symbols(rows,parts,candidates)
    log.append(dict(bounds=[first,top,last,bottom],ocr=candidates,value=value))
    return value if value and MODEL.fullmatch(value) else None


def supporting_face(rows, anchor):
    """Follow a flat face from the caption to its actual perimeter, including sloping edges."""
    x,y,right,bottom=anchor
    height,width=len(rows),len(rows[0])
    if min(x,y)<3 or right>=width-2 or bottom>=height-2:
        return
    pad=max(3,(bottom-y)//2)
    samples=[]
    for scan in (max(1,y-pad),min(height-2,bottom+pad),y-2,bottom+1):
        strip=rows[scan][x:right]
        if not strip:
            continue
        shade,count=Counter(strip).most_common(1)[0]
        if shade<155 or count!=len(strip):
            continue
        swatch=bytes([shade])
        left=len(rows[scan][:x+1].rstrip(swatch))
        end=width-len(rows[scan][right-1:].lstrip(swatch))
        if left<x-3 and end>right+3 and 0<left<end<width:
            samples.append((end-left,shade,scan,left,end))
    if not samples:
        return
    _,shade,scan,left,end=max(samples)
    pattern=re.compile(re.escape(bytes([shade]))+b"+")
    spans={scan:(left,end)}
    for step in (-1,1):
        previous=[(left,end)]
        for j in range(scan+step,-1 if step==-1 else height,step):
            active=[]
            i=0
            for found in pattern.finditer(rows[j]):
                a,z=found.span()
                while i<len(previous) and previous[i][1]<=a:
                    i+=1
                if i==len(previous):
                    break
                if previous[i][0]<z:
                    active.append((a,z))
            if not active:
                break
            spans[j]=(active[0][0],active[-1][1])
            previous=active
    top,last=min(spans),max(spans)
    left=min(a for a,z in spans.values())
    right=max(z for a,z in spans.values())
    if min(top,left)<2 or last+2>=height or right+2>=width or (last-top)<2*(bottom-y):
        return
    # Every exposed side must have contrast against this surface. This defeats
    # a clipped face, a white page margin, and text isolated inside another object.
    for j in range(top,last+1):
        a,z=spans[j]
        if max(rows[j][a-1],rows[j][z])>shade-18:
            return
        for neighbour in (j-1,j+1):
            na,nz=spans.get(neighbour,(z,z))
            exposed=(rows[neighbour][a:min(z,na)],rows[neighbour][max(a,nz):z])
            if any(part and max(part)>shade-18 for part in exposed):
                return
    return shade,spans,[left,top,right,last+1]


def direct_model(data,material,log,page,rows):
    """Bind a single printed model row to the same closed physical face as its caption."""
    w,h=page["width"],page["height"]
    text=[(compact(s),pixels(box,w,h)) for s,box in lines_by_row(page)]
    titles=[(s,box) for s,box in text if PACKAGE_TITLE.fullmatch(s)]
    if len(titles)!=1:
        return
    title,anchor=titles[0]
    surface=supporting_face(rows,anchor)
    if not surface:
        return
    shade,spans,face=surface
    if not all(encloses(face,b) for _,b in text):
        return
    # Native ink bands keep a missed continuation, a second object and an opaque
    # patch visible, even if the page OCR silently omitted them.
    bands=[]
    swatch=bytes([shade])
    for y,(l,r) in sorted(spans.items()):
        strip=rows[y][l:r]
        start=l+len(strip)-len(strip.lstrip(swatch))
        end=l+len(strip.rstrip(swatch))
        if start>=end:
            continue
        if bands and bands[-1][-1][0]+1==y:
            bands[-1].append((y,start,end))
        else:
            bands.append([(y,start,end)])
    if len(bands)>16:
        return
    native=[]
    for group in bands:
        box=[min(a for _,a,z in group),group[0][0],max(z for _,a,z in group),group[-1][0]+1]
        x,y,r,b=box
        if (b-y<=max(2,(anchor[3]-anchor[1])*.18) and r-x>=3*(anchor[3]-anchor[1])
                and len({(a,z) for _,a,z in group})==1
                and all(line[x:r].count(line[x])==r-x for line in rows[y:b])):
            continue  # Thin uniform printing rule; never ignore an inscription.
        native.append(box)
    if not 2<=len(native)<=8:
        return
    for _,(x,y,r,b) in text:
        if not any(min(r,z)>max(x,a) and min(b,end)-max(y,start)>.30*min(b-y,end-start)
                   for a,start,z,end in native):
            return
    panel=recognize(data,material,face)
    views=[word_boxes(page),word_boxes(panel,face)]
    source={k:material[k] for k in ("material_id","page_index")}
    def ref(box):
        return dict(source,bbox=normalize(box,w,h))
    reads=[]
    locations=[]
    saw_title=False
    for box in native:
        x,y,r,b=box
        if b-y<3 or r-x<3 or any(not (spans[j][0]<=x<r<=spans[j][1]) for j in range(y,b)):
            return
        # The background can be darker than a conventional white label. Test
        # large uniform blocks on just the nonbackground ink of this row.
        grey=[raw[x:r].replace(swatch,b"\xff") for raw in rows[y:b]]
        if opaque_patch(grey,[0,0,r-x,b-y]):
            return
        observed=[]
        for words in views:
            selected=sorted((bb[0],s) for s,bb in words
                            if x-(b-y)*.35<=(bb[0]+bb[2])/2<=r+(b-y)*.35
                            and min(bb[3],b)-max(bb[1],y)>.30*min(bb[3]-bb[1],b-y))
            observed.append(compact("".join(s for _,s in selected)))
        if observed[0]==title:
            if saw_title:
                return
            if observed[1]!=title:
                pad=max(3,(b-y)//2)
                roi=[max(0,x-pad),max(0,y-pad),min(w,r+pad),min(h,b+pad)]
                reread=[compact(s) for s,_ in lines_by_row(recognize(data,material,roi,scale=1))]
                if reread!=[title]:
                    return
            saw_title=True
            continue
        if not all(re.match(r"^(?:旧型号|型号)[:.。．·]",s) for s in observed):
            # A named, fully reread non-identity field may share the face.
            if observed[0]==observed[1] and re.fullmatch(r"(?:产品名称|品名|批次号|材质|产地|颜色)[:：][^:：]{1,64}",observed[0]):
                continue
            return
        if len({re.split(r"[:.。．·]",s,maxsplit=1)[0] for s in observed})!=1:
            return
        area=value_crop(None,rows,box,{})
        if not area:
            return
        ident=ink_box(rows,[area[0],y,r,b])
        if not ident:
            return
        a,t,z,bt=ident
        parts=[p for p,_ in glyphs(rows,[a-4,t-4,z+4,bt+4])]
        value=endpoint(rows,parts,views,box,reads)
        if not value:
            return
        locations.append((value,box))
    if not saw_title or len(locations)!=1:
        return
    value,box=locations[0]
    log["direct_package_model"]=dict(heading=title,surface_px=face,shade=shade,fields=reads)
    return IdentityPage(source=source,regions=[ref(face),ref(anchor),ref(box)],kind="package",
                        value=value,complete=True,sha256=log["sha256"],
                        basis=f"同一闭合包装面印有“{title}”与型号 {value}，已复核完整型号行和印刷字形。")


def inspect_page(data,material,log,*,page_rows=None):
    role=material["role"]
    if role not in {"package_photos","certificate_pages"} or material["media_type"]!="image/png":
        return
    if page_rows is None:
        page=recognize(data,material)
        rows=pixel_rows(page)
    else:
        page,rows=page_rows
    if role=="package_photos":
        direct=direct_model(data,material,log,page,rows)
        if direct:
            return direct
    w,h=page["width"],page["height"]
    layers=_ruled_layers(rows)
    lines=[(compact(s),pixels(box,w,h)) for s,box in lines_by_row(page)]
    if len(layers)==1 and role=="certificate_pages":
        # The photocopied sheet can have just one dark perimeter, with the
        # title and all record rows on the same white page.
        frame,line,_,paper=layers[0]
        l,t,r,b=frame
        if min(paper,rows[0][0])<245:
            return
        bands=runs(min(raw[l+line:r-line])<245 for raw in rows[t+line:b-line])
        if not bands:
            return
        a,z=bands[0]
        header=ink_box(rows,[l+line,t+line+a,r-line,t+line+z])
        if not header or len(bands)>1 and bands[1][0]-z<(z-a)*.35:
            return
        titles=[(s,box) for s,box in lines if min(box[3],header[3])-max(box[1],header[1])>
                .4*min(box[3]-box[1],header[3]-header[1])]
        inner=[l+line,t+line+z,r-line,b-line]
    elif len(layers)==2:
        (outer,stroke,_,shade),(frame,line,_,paper)=layers
        if not encloses(outer,frame) or paper<245 or abs(paper-shade)<15:
            return
        l,t,r,b=frame
        fl,ft,fr,fb=outer
        inner=[l+line,t+line,r-line,b-line]
        header=ink_box(rows,[fl+stroke,ft+stroke,fr-stroke,t])
        titles=[(s,box) for s,box in lines if box[3]<t]
    else:
        return
    if not header or len(titles)!=1:
        return
    title,title_box=titles[0]
    if (role=="package_photos" and not PACKAGE_TITLE.fullmatch(title)
            or role=="certificate_pages" and title not in PROOF_TITLES
            or max(abs(a-b) for a,b in zip(header,title_box))>.5*(header[3]-header[1])):
        return
    # Confirm the physical page perimeter and account for every mark outside the record.
    for y,raw in enumerate(rows):
        expected=bytearray([rows[0][0]])*w
        for (xl,yt,xr,yb),thickness,edge,fill in layers:
            if yt<=y<yb:
                expected[xl:xr]=bytes([edge])*(xr-xl)
                if yt+thickness<=y<yb-thickness:
                    expected[xl+thickness:xr-thickness]=bytes([fill])*(xr-xl-2*thickness)
        if inner[1]<=y<inner[3]:
            expected[inner[0]:inner[2]]=raw[inner[0]:inner[2]]
        if header[1]-2<=y<header[3]+2:
            expected[header[0]-2:header[2]+2]=raw[header[0]-2:header[2]+2]
        if expected!=raw:
            return
    if opaque_patch(rows,inner):
        return
    local=recognize(data,material,frame)
    views=[word_boxes(page),word_boxes(local,frame)]
    src={k:material[k] for k in ("material_id","page_index")}
    def ref(box):
        return dict(src,bbox=normalize(box,w,h))
    regions=[ref(header),ref(frame)]
    records=[]
    reads=[]
    pairs=[]
    print_boxes=[]
    printed=None
    spans=runs(min(line[inner[0]:inner[2]])<245 for line in rows[inner[1]:inner[3]])
    if len(spans)>24:
        return
    for a,z in spans:
        band=ink_box(rows,[inner[0],inner[1]+a,inner[2],inner[1]+z])
        if not band:
            return
        x,y,right,bottom=band
        pieces=glyphs(rows,[x-4,y-4,right+4,bottom+4])
        print_boxes.extend(rect for rect,_ in pieces)
        row_words=[sorted((bb[0],s,bb) for s,bb in words if x-3<=(bb[0]+bb[2])/2<=right+3
                          and min(bb[3],bottom)-max(bb[1],y)>.3*min(bb[3]-bb[1],bottom-y))
                   for words in views]
        if role=="certificate_pages":
            numbering=[PAGE_COUNT.fullmatch(compact("".join(s for _,s,_ in words))) for words in row_words]
            if any(numbering):
                if not all(numbering) or printed is not None:
                    return
                numbers=[tuple(int(v) for v in match.groups() if v is not None) for match in numbering]
                if numbers[0]!=numbers[1] or not 1<=numbers[0][0]<=numbers[0][1]:
                    return
                printed=numbers[0]
                regions.append(ref(band))
                continue
        delimiters=[i for i,(rect,ink_runs) in enumerate(pieces) if i and len(ink_runs)==2
                    and rect[2]-rect[0]<.5*(rect[3]-rect[1]) and
                    all(end-start<=rect[2]-rect[0]+2 for start,end in ink_runs)]
        if len(delimiters)!=1:
            return
        i=delimiters[0]
        colon=pieces[i][0]
        keys=[]
        for words in row_words:
            prefix="".join(s for _,s,bb in words if (bb[0]+bb[2])/2<colon[0])
            keys.append(prefix.rstrip(":：.．。·"))
        if keys[0]!=keys[1]:
            return
        key=keys[0]
        allowed={"型号","旧型号"} if role=="package_photos" else RELATIONS|CATALOG
        if key not in allowed:
            return
        parts=[p for p,_ in pieces[i+1:]]
        regions.append(ref(band))
        if not parts:
            records.append((key,""))
            continue
        if key in RELATIONS:
            arrows=[(n,d) for n,p in enumerate(parts) if (d:=direction(rows,p))]
            if len(arrows)!=1:
                return
            n,d=arrows[0]
            left=endpoint(rows,parts[:n],views,band,reads)
            right=endpoint(rows,parts[n+1:],views,band,reads)
            if not left or not right:
                return
            if d in ("→","↔"):
                pairs.append((left,right))
            if d in ("←","↔"):
                pairs.append((right,left))
            records.append((key,left+d+right))
            regions.append(ref(parts[n]))
        else:
            value=endpoint(rows,parts,views,band,reads)
            if not value:
                return
            records.append((key,value))
    # A pale cover can be too light for OCR and for dark-component detection.
    # Require the original paper tone everywhere outside verified printed glyphs.
    for y in range(inner[1],inner[3]):
        strip=bytearray(rows[y][inner[0]:inner[2]])
        for x0,y0,x1,y1 in print_boxes:
            if y0-2<=y<y1+2:
                a=max(0,x0-inner[0]-2)
                z=min(len(strip),x1-inner[0]+2)
                strip[a:z]=bytes([paper])*(z-a)
        if strip.count(paper)!=len(strip):
            return
    log["replacement_record"]=dict(title=title,fields=records,endpoint_reads=reads,pairs=pairs,printed=printed)
    common=dict(source=src,regions=regions,sha256=log["sha256"],complete=True,
                basis=f"{title}的完整记录栏读数为 {records}。")
    if role=="package_photos":
        if len(records)==1 and records[0][1]:
            return IdentityPage(**common,kind="package",value=records[0][1])
        return
    if printed:
        common.update(printed_page=printed[0],printed_total=printed[1])
        common["basis"]+=f" 印刷页码为第{printed[0]}页，共{printed[1]}页。"
    return IdentityPage(**common,kind="proof" if any(v for _,v in records) else "blank_proof",pairs=pairs)

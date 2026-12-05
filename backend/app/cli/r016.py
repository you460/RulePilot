"""Field observation from supplied image bytes; no network access."""
import re
from collections import Counter
from .b001_extract import recognize,pixel_rows
from app.rules.r016 import AddressField

def clean(s):return ''.join(s.split()).replace('裝','装').replace('籤','签')

def union(boxes):return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]

def contains(a,b):return a[0]<=b[0] and a[1]<=b[1] and a[2]>=b[2] and a[3]>=b[3]

def meet(a,b):return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]

def tokens(ocr,k):

    words=[]

    for line in ocr['lines']:

        for word in line['words']:

            x,y,w,h=word['rect'];words.append(dict(text=word['text'],box=[round(x/k),round(y/k),round((x+w)/k),round((y+h)/k)]))

    return words

def anchors(ocr,k,pattern):

    found=[]

    for line in ocr['lines']:

        words=tokens({'lines':[line]},k)

        for i in range(len(words)):

            for stop in range(i+1,len(words)+1):

                if clean(''.join(w['text'] for w in words[i:stop]))==pattern:

                    found.append(union([w['box'] for w in words[i:stop]]))

    return found

def frames(rows,anchor):

    # A closed rectilinear contour needs matching horizontal ends and BOTH intact sides.

    h=len(rows);w=len(rows[0]);result=[];tops={}

    for y,row in enumerate(rows):

        if anchor[1]<=y<anchor[3]:continue

        for m in re.finditer(rb'[\x00-\x91]{32,}',row):

            x,r=m.span()

            if not (0<x<anchor[0] and anchor[2]<r<w and 0<y<h-1):continue

            if y<anchor[1]:tops[x,r]=y

            elif (x,r) in tops:

                top=tops[x,r]

                if all(rr[x]<=145 and rr[r-1]<=145 for rr in rows[top:y+1]):

                    result.append([x,top,r,y+1])

    return sorted(result,key=lambda b:(b[2]-b[0])*(b[3]-b[1]))

def qr_region(rows,frame):

    # Check three 7x7 finder patterns and their square geometry. Never decode modules.

    x0,y0,x1,y1=frame;marks=[]

    for y in range(y0+2,y1-2):

        runs=list(re.finditer(rb'[\x00-\x80]+',rows[y][x0:x1]))

        for a,b,c in zip(runs,runs[1:],runs[2:]):

            n=a.end()-a.start()

            if n<2 or (b.start()-a.end(),b.end()-b.start(),c.start()-b.end(),c.end()-c.start())!=(n,3*n,n,n):continue

            left=x0+a.start();cx=left+3*n+n//2

            top=y

            while top>y0 and rows[top-1][cx]<=128:top-=1

            top-=2*n

            if top<=y0 or top+7*n>=y1:continue

            if (left,top,n) in marks:continue

            ok=all((rows[top+v*n+n//2][left+u*n+n//2]<=128)==(min(u,v,6-u,6-v)!=1)

                   for v in range(7) for u in range(7))

            if ok:marks.append((left,top,n))

    boxes=[]

    for x,y,n in marks:

        for xx,yy,nn in marks:

            if nn==n and yy==y and xx>x+7*n and (x,y+xx-x,n) in marks:

                boxes.append([x,y,xx+7*n,y+xx-x+7*n])

    return boxes

def ink_bbox(rows,box,threshold=175):

    x,y,r,b=box

    spans=[(m.start()+x,i,m.end()+x,i+1) for i in range(y,b) for m in re.finditer(bytes([91,0,45,threshold,93])+b'+',rows[i][x:r])]

    return union(spans) if spans else None

def align_text(rows,ocr_box):

    # Keep only the nearest continuous band of ink beside the OCR word.

    x,y,r,b=ocr_box; k=max(8,b-y)

    left=max(0,x-k//2);right=min(len(rows[0]),r+k//2)

    top=max(0,y-k);bottom=min(len(rows),b+k)

    groups=[]

    for i in range(top,bottom):

        if min(rows[i][left:right])>145:continue

        if not groups or i-groups[-1][-1]>3:groups.append([])

        groups[-1].append(i)

    bands=[g for g in groups if len(g)>k//3 and g[-1]-g[0]<2*k]

    if not bands:return None

    band=min(bands,key=lambda g:abs((g[0]+g[-1])-(y+b)))

    box=ink_bbox(rows,[left,band[0],right,band[-1]+1])

    if not box or abs(box[0]-x)>k or abs(box[2]-r)>k:return None

    return box



def occlusion(rows,box):

    if not box:return None

    x,y,r,b=box

    if r-x<24 or b-y<10:return None

    counts=Counter(v for row in rows[y+2:b-2] for v in row[x+2:r-2])

    # Anti-aliased diagonal printing can contain intermediate grays. Require

    # opaque nonpaper coverage and tonal contrast across the whole interior.

    colors=counts.most_common(4);n=sum(counts.values())

    dark_to_light=sorted(counts)

    def quantile(fraction):

        accumulated=0

        for value in dark_to_light:

            accumulated+=counts[value]

            if accumulated>=fraction*n:return value

    if quantile(.98)>230 or quantile(.90)-quantile(.10)<45:return None

    # Measure diagonal persistence and horizontal changes on the interior.

    samples=[(rows[i][j],rows[i][j+1],rows[i+1][j+1],rows[i+1][j-1])

             for i in range(y+2,b-2,2) for j in range(x+2,r-2,3)]

    changed=sum(a!=b for a,b,_,_ in samples)/len(samples)

    diagonal=max(sum(a==t[k] for t in samples for a in [t[0]])/len(samples) for k in (2,3))

    if changed>.13 and diagonal>.94:return dict(region=box,dominant=colors,diagonal_agreement=diagonal,horizontal_change=changed)

def expand(b,p):return [b[0]-p,b[1]-p,b[2]+p,b[3]+p]

def corroborate_split(rows, native, pieces, ink, enlarged):
    """Accept a two-token OCR split only with an intact corroborating word and measured ink seam."""
    if len(native) != 1 or len(pieces) != 2:
        return None
    first, second = pieces
    literal = native[0]["text"]
    if not literal or any(not w["text"] for w in pieces) or any(c.isspace() for c in literal):
        return None
    if literal != first["text"] + second["text"]:
        return None
    if not any(all(piece in tokens({"lines": [line]}, 2) for piece in pieces) for line in enlarged["lines"]):
        return None
    left, right = first["box"], second["box"]
    overlap = min(left[3], right[3]) - max(left[1], right[1])
    height = ink[3] - ink[1]
    if overlap < 0.7 * max(left[3]-left[1], right[3]-right[1]):
        return None
    if not 0 <= right[0]-left[2] <= 3:
        return None
    if not all(contains(expand(box, 4), ink) for box in (native[0]["box"], union([left, right]))):
        return None
    x, y, r, bottom = ink
    projection = bytes(any(row[i] < 175 for row in rows[y:bottom]) for i in range(x, r))
    gaps = [(x+m.start(), x+m.end()) for m in re.finditer(b"\x00+", projection)]
    # An actual white gutter must adjoin BOTH OCR endpoints. Compare its width
    # to other inter-stroke gaps in this print, capped in original pixels.
    seams = [(a,b) for a,b in gaps if abs(a-left[2]) <= 2 and abs(b-right[0]) <= 2]
    if len(seams) != 1:
        return None
    start, end = seams[0]
    peers = [b-a for a,b in gaps if (a,b) != seams[0]]
    if not peers or max(peers) > min(3, height*0.12) or end-start > max(peers):
        return None
    return dict(raw_pieces=[first["text"], second["text"]], seam=[start,end],
                gap_px=end-start, peer_gaps_px=peers, ink_height_px=height)

def field_table(rows, enlarged, cap):
    """Prove separate rows by visible gutters, caption OCR and common value starts."""
    contours = frames(rows, cap)
    if len(contours) != 2:
        return None
    label, package = contours
    marks = anchors(enlarged, 2, '包装')
    if not any(contains(package, m) and not meet(label, m) for m in marks):
        return None
    left, top, right, bottom = label
    height = cap[3] - cap[1]
    bands = []
    for y in range(top+2, bottom-2):
        if min(rows[y][left+2:right-2]) > 160:
            continue
        if not bands or y-bands[-1][1] > 3:
            bands.append([y,y+1])
        else:
            bands[-1][1] = y+1
    peers, starts, target_start = [], [], None
    seen_target = False
    words = tokens(enlarged, 2)
    for y, end in bands:
        if end-y > 2.5*height:
            return None
        band = [left+2,y,right-2,end]
        ink = ink_bbox(rows, band)
        if not ink or abs(ink[0]-cap[0]) > height*.65:
            return None
        cols = bytes(any(row[x]<175 for row in rows[y:end]) for x in range(ink[0],ink[2]))
        gutter = re.search(bytes([0])+b'{'+str(max(8,round(1.6*height))).encode()+b',}', cols)
        split = ink[0]+gutter.start() if gutter else ink[2]
        key = [ink[0],y,split,end]
        name = ''.join(w['text'] for w in sorted(words,key=lambda w:w['box'][0])
                       if contains(expand(key,4),w['box']))
        named = bool(re.fullmatch(r'[㐀-鿿]{2,12}',clean(name)))
        clearance = max(y-cap[3],cap[1]-end)
        # A short foreign key, in its own ink band and column, cannot be the
        # full address caption at this print scale. Never assign it a reading.
        isolated_short = (
            not meet(key,cap) and gutter is not None and clearance >= height
            and .65*height <= end-y <= 1.5*height
            and .65*height <= split-ink[0] <= .65*(cap[2]-cap[0])
        )
        if not named and not isolated_short:
            return None
        start = ink[0]+gutter.end() if gutter else None
        if meet(key,cap):
            if seen_target or clean(name) != '支持地址':
                return None
            seen_target = True
            target_start = start
        else:
            if start is None or clean(name)=='支持地址' or meet(expand(cap,height),band):
                return None
            peers.append(dict(name=name if named else None,proof="named" if named else "separate_short_key",clearance_px=clearance,caption=key,value=[start,y,ink[2],end],band=ink))
            starts.append(start)
    if not seen_target or len(peers)<2 or not any(row["name"] for row in peers) or max(starts)-min(starts)>height:
        return None
    if target_start is not None and any(abs(target_start-x)>height for x in starts):
        return None
    return label, package, peers

def same_print(rows, first, second):
    """Compare two already localized glyphs, including aspect and foreground shape."""
    boxes=[ink_bbox(rows,b,155) for b in (first,second)]
    if not all(boxes):
        return False
    masks=[]
    ratios=[]
    for l,t,r,b in boxes:
        if min(r-l,b-t)<10:
            return False
        ratios.append((r-l)/(b-t))
        masks.append({(x,y) for y in range(28) for x in range(28)
                      if rows[t+int((y+.5)*(b-t)/28)][l+int((x+.5)*(r-l)/28)]<155})
    return abs(ratios[0]/ratios[1]-1)<.12 and len(masks[0]&masks[1])>.78*len(masks[0]|masks[1])


def confirmed_header(rows,native,enlarged,titles):
    """Pair exact native header with its disputed glyph printed again in the label."""
    heads=anchors(native,1,'包装正面')
    if len(heads)!=1 or len(titles)!=1:
        return []
    head=heads[0]
    original=tokens(native,1)
    cells=[v for v in original if contains(head,v['box'])]
    peers=[v for v in original if contains(expand(titles[0],4),v['box'])]
    enlarged_cells=[v for v in tokens(enlarged,2) if contains(expand(head,3),v['box'])]
    if [c['text'] for c in cells]!=list('包装正面') or len(enlarged_cells)!=4:
        return []
    changed=[i for i in range(4) if cells[i]['text']!=enlarged_cells[i]['text']]
    if len(changed)!=1 or changed[0] not in (0,1):
        return []
    i=changed[0]
    copies=[v for v in peers if v['text']==cells[i]['text']]
    if len(copies)!=1 or not all(meet(a['box'],b['box']) for a,b in zip(cells,enlarged_cells)):
        return []
    return [head] if same_print(rows,cells[i]['box'],copies[0]['box']) else []


def isolated_code(rows,code,lane,label):
    """Require a uniform square module grid, bright quiet area and otherwise blank value lane."""
    x,y,r,b=code
    side=r-x
    if side!=b-y or not contains(lane,code):
        return False
    for cells in range(21,178,4):
        if side%cells or side//cells<2:
            continue
        n=side//cells
        if not contains(label,expand(code,2*n)):
            continue
        if not all(all(max(line[i:i+n])<=128 for line in rows[j:j+n]) or
                   all(min(line[i:i+n])>=240 for line in rows[j:j+n])
                   for j in range(y,b,n) for i in range(x,r,n)):
            continue
        for left,top,right,bottom in (lane,expand(code,2*n)):
            if any(min((line[left:x]+line[r:right]) if y<=j<b else line[left:right],default=255)<240
                   for j,line in enumerate(rows[top:bottom],top)):
                break
        else:
            return True
    return False


def printed_separator(rows,ink):
    """Distinguish a two-dot colon from a baseline period before the slash run."""
    from .r026 import components, bounds
    l,t,r,b=ink
    band=[row[l:r] for row in rows[t:b]]
    height=b-t
    parts=sorted(((bounds(spans),spans) for spans in components(band,re.compile(rb'[\x00-\x91]+'))),
                 key=lambda item:item[0][0])
    slashes=[]
    for i,(bb,spans) in enumerate(parts):
        x,y,right,bottom=bb
        if bottom-y<.60*height or not .20<(right-x)/(bottom-y)<.85 or len(spans)!=bottom-y:
            continue
        centers=[(a+c)/2 for _,a,c in spans]
        if not all(a>=b-.5 for a,b in zip(centers,centers[1:])) or centers[0]-centers[-1]<.19*height:
            continue
        if max(c-a for _,a,c in spans)>.29*height:
            continue
        slashes.append(i)
    if not slashes:
        return None
    first=slashes[0]
    count=1
    while first+count in slashes:
        count+=1
    if first<2 or count<2:
        return None
    dots=sorted([parts[first-2][0],parts[first-1][0]],key=lambda bb:bb[1])
    a,z=dots
    def small_dot(bb):
        return (.045*height<=bb[2]-bb[0]<=.25*height and .045*height<=bb[3]-bb[1]<=.25*height
                and .55<(bb[2]-bb[0])/(bb[3]-bb[1])<1.8)
    if not all(map(small_dot,dots)):
        previous=parts[first-2][0]
        point=parts[first-1][0]
        if (small_dot(point) and previous[3]-previous[1]>.43*height
                and abs(point[3]-previous[3])<.11*height
                and 0<=point[0]-previous[2]<.30*height
                and -.12*height<parts[first][0][0]-point[2]<.36*height
                and all(min(row[point[0]:point[2]])>190 for row in band[previous[1]:point[1]-1])):
            return dict(mark='.',mark_px=[point[0]+l,point[1]+t,point[2]+l,point[3]+t],slashes=count)
        return None
    if abs(a[0]+a[2]-z[0]-z[2])>.12*height or not .12*height<z[1]-a[3]<.65*height:
        return None
    if not -.12*height<parts[first][0][0]-z[2]<.36*height:
        return None
    return dict(mark=':',mark_px=[l+min(a[0],z[0]),t+a[1],l+max(a[2],z[2]),t+z[3]],slashes=count)


def verified_line(data,material,rows,ink,native,enlarged):
    """Re-read one ink line. Never bridge independent addresses or erase a printed space."""
    x,y,r,b=ink
    height=b-y
    proof=printed_separator(rows,ink)
    if not proof or height<12:
        return None
    pad=max(8,height//2)
    region=[max(0,x-pad),max(0,y-pad),min(len(rows[0]),r+pad),min(len(rows),b+pad)]
    crop=recognize(data,material,region)
    local=tokens(crop,2)
    for word in local:
        l,t,right,bottom=word['box']
        word['box']=[l+region[0],t+region[1],right+region[0],bottom+region[1]]
    votes={}
    for words in (native,enlarged,local):
        words=sorted(words,key=lambda w:w['box'][0])
        if not words or not contains(expand(union([v['box'] for v in words]),5),ink):
            continue
        literal=''.join(v['text'] for v in words)
        mark=r'[:：•]' if proof['mark']==':' else r'\.'
        match=re.fullmatch(r'([A-Za-z]+)'+mark+r'(/+)([A-Za-z0-9._~/?#=+%&-]*)',literal)
        if not match or len(match[2])!=proof['slashes']:
            continue
        literal=match[1]+proof['mark']+match[2]+match[3]
        votes.setdefault(literal,[]).append(words)
    accepted=[(v,seqs) for v,seqs in votes.items() if len(seqs)>=2]
    if len(accepted)!=1:
        return None
    literal,seqs=accepted[0]
    occupied=bytes(any(line[col]<175 for line in rows[y:b]) for col in range(x,r))
    gaps=[(x+m.start(),x+m.end()) for m in re.finditer(b'\x00+',occupied)]
    gaps.sort(key=lambda gap:gap[1]-gap[0],reverse=True)
    if gaps and gaps[0][1]-gaps[0][0]>.24*height:
        left,right=gaps[0]
        width=right-left
        if not .29*height<=width<=.92*height or any(z-a>min(.23*height,width*.53) for a,z in gaps[1:]):
            return None
        splits=[]
        for words in seqs:
            offset=0
            for prev,nxt in zip(words,words[1:]):
                offset+=len(prev['text'])
                if abs(prev['box'][2]-left)<=3 and abs(nxt['box'][0]-right)<=3:
                    splits.append(offset)
        if len(splits)<2 or len(set(splits))!=1 or not 0<splits[0]<literal.index(proof['mark']):
            return None
        pos=splits[0]
        literal=literal[:pos]+' '+literal[pos:]
        proof['printed_space_px']=[left,right]
    # A positive address needs at least one intact OCR transcription. Several
    # segmentations that only agree after joining are insufficient for a pass.
    if re.match(r'https://[^/?#]',literal) and not any(len(words)==1 for words in seqs):
        return None
    return dict(literal=literal,geometry=proof,region=region,local=local)




def inspect(data,material):

    o=recognize(data,material);rows=pixel_rows(o);h=len(rows);w=len(rows[0])

    s=recognize(data,material,[0,0,w,h]);log=dict(size=[w,h],native=o,second=s,state='unknown',basis=[])

    def unknown(why):log['basis'].append(why);return log

    caps=anchors(s,2,'支持地址');packages=anchors(s,2,'包装正面');titles=anchors(s,2,'包装标签')

    if not packages:
        packages=confirmed_header(rows,o,s,titles)
        if packages:
            log["repeated_header_glyph"]=packages
    log.update(caption_candidates=caps,package_marks=packages,label_marks=titles)

    if len(caps)!=1:return unknown('支持地址栏名不唯一或不可读')

    cap=align_text(rows,caps[0])

    titles=[b for t in titles if (b:=align_text(rows,t)) is not None]

    if not cap:return unknown('栏名没有对应的物理墨迹带')
    fh=max(12,cap[3]-cap[1])
    table_rows=[]
    if not titles:
        table=field_table(rows,s,cap)
        if table is None:return unknown('未确认闭合包装内唯一的地址栏与同列多行值区')
        label,package,table_rows=table
        log.update(caption=cap,label=label,package=package,table_rows=table_rows)
    else:
        log['caption']=cap;log['physical_label_title']=titles
        cs=frames(rows,cap)
        labels=[b for b in cs if any(contains(b,title) for title in titles)]
        if not labels:return unknown('未确认包围该栏及标签标题的完整闭合轮廓')
        label=labels[0];log['label']=label
        packs=[b for b in cs if b!=label and contains(b,label) and any(contains(b,p) and not meet(label,p) for p in packages)]
        if not packs:return unknown('完整包装轮廓或标签框外的包装正面标识未确认')
        log['package']=packs[0]
    lane=[cap[2]+1,max(label[1]+2,cap[1]-fh),label[2]-2,min(label[3]-2,cap[3]+fh)]

    log['value_lane']=lane

    syms=qr_region(rows,label);log['qr_geometry']=syms

    overlapping=[q for q in syms if meet(q,lane)]
    code_only=len(overlapping)==1 and isolated_code(rows,overlapping[0],lane,label)
    if overlapping and not code_only:return unknown('码形与取值带相交，未能确认独立纯码区域')

    def lane_read(ocr,scale):

        words=[v for v in tokens(ocr,scale) if contains(expand(lane,1),v['box'])]

        return sorted(words,key=lambda v:v['box'][0])

    a=lane_read(o,1);b=lane_read(s,2)

    log.update(native_value=a,second_value=b)

    ink=ink_bbox(rows,lane);log['ink_in_lane']=ink

    # Check the rest of the white label. Unknown marks may be continuations or damage.

    masks=[expand(cap,4),*[expand(t,4) for t in titles],*syms,lane]

    masks.extend(row["band"] for row in table_rows)
    words=tokens(s,2);notes=[]

    for line in s['lines']:

        if not re.search('[:：]',line['text']) or '://' in clean(line['text']):continue

        box=union([v['box'] for v in tokens({'lines':[line]},2)])

        if not contains(label,box) or meet(box,lane):continue

        peers=[v['box'] for v in words if contains(label,v['box']) and not any(meet(v['box'],q) for q in syms)

               and box[1]<=(v['box'][1]+v['box'][3])/2<=box[3] and v['box'][2]>=box[0]]

        notes.append(union([box,*peers]))

    masks.extend(expand(note,4) for note in notes);log['separate_caption_rows']=notes

    residual=[]

    for y in range(label[1]+2,label[3]-2):

        row=bytearray(rows[y])

        for l,t,r,bot in masks:

            if t<=y<bot:

                l=max(0,l);r=min(w,r);row[l:r]=b'\xff'*(r-l)

        for m in re.finditer(rb'[\x00-\x98]{2,}',row[label[0]+2:label[2]-2]):

            residual.append([label[0]+2+m.start(),y,label[0]+2+m.end(),y+1])

    log['unassigned_ink']=union(residual) if residual else None

    if residual:return unknown('标签内另有未归属印迹，不能确认字段范围')

    if code_only:
        code=overlapping[0]
        if any(not (code[0] <= (v['box'][0]+v['box'][2])/2 < code[2]
                    and code[1] <= (v['box'][1]+v['box'][3])/2 < code[3]) for v in a+b):
            return unknown('二维码外存在未确认读数')
        log.update(state='blank',basis=['三处定位图案与方格布局可见；完整栏内除二维码外底色连续明亮。'])
        return log
    if ink is None:

        # Require uniformly bright paper throughout the lane, not just no OCR words.

        lo=min(min(r[lane[0]:lane[2]]) for r in rows[lane[1]:lane[3]])

        log['lane_min_brightness']=lo

        if lo<240 or a or b:return unknown('取值带底色或读数不能确认')

        log.update(state='blank',basis=['闭合包装与标签，栏名可读，取值带连续明亮，标签内其它印迹已定位']);return log

    patch=occlusion(rows,ink)

    if patch:

        log.update(state='occluded',occlusion=patch,basis=['取值带存在有界不透明斜纹，底层文字不可确认']);return log

    def reread(why):
        checked=verified_line(data,material,rows,ink,a,b)
        if not checked:
            return unknown(why)
        log.update(state='text',text=checked['literal'],text_bbox=ink,local_confirmation=checked,
                   basis=['完整地址行经原尺度、放大或局部复读；核对前缀分隔标点、斜线数和内部字距。'])
        return log
    split = corroborate_split(rows, a, b, ink, s)
    if split:
        log["confirmed_split"] = split
        literal = a[0]["text"]
        box = a[0]["box"]
        other = union([piece["box"] for piece in b])
    else:
        if len(a)!=1 or len(b)!=1:
            return reread('取值带无唯一的双读单段；存在分词、缺读或同排多段')
        literal=a[0]['text'];box=a[0]['box'];other=b[0]['box']
        if not literal or literal!=b[0]['text'] or any(c.isspace() for c in literal):
            return reread('两次原文字面不一致，或一个词框内仍有分段')

    if not contains(expand(box,4),ink) or not contains(expand(other,4),ink):

        return reread('同排墨迹未被两次单段词框完整覆盖')

    x,y,r,bot=ink

    occupied=[any(row[i]<175 for row in rows[y:bot]) for i in range(x,r)]

    gap=max((len(g) for g in ''.join('x' if v else ' ' for v in occupied).split('x')),default=0)

    log['longest_internal_blank_px']=gap

    if gap>max(3,(bot-y)*.45):

        return reread('词框内有过宽空隙，无法归作单个连续值')

    log.update(state='text',text=literal,text_bbox=box,

               basis=['原尺度单词与放大同排两词逐字相符，原图接缝符合该值内部字距且两读覆盖全部墨迹' if split else '完整载体与字段范围内，两尺度均为同一连续单段，原字面相同且覆盖墨迹'])

    return log


def inspect_page(data,material,log):
    obs=inspect(data,material)
    log.update(obs)
    src={k:material[k] for k in ("material_id","page_index")}
    w,h=obs["size"]
    box=(obs.get("text_bbox") or obs.get("occlusion",{}).get("region")
         or obs.get("value_lane") or obs.get("caption"))
    if box:
        src["bbox"]=[x/scale for x,scale in zip(box,(w,h,w,h),strict=True)]
    return AddressField(source=src,state=obs["state"],text=obs.get("text"),
                        basis="；".join(obs["basis"]),code_visible=bool(obs.get("qr_geometry")))

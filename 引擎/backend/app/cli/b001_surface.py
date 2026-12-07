"""Localize closed, flat panels on a packaging photo. These are observations only."""
import re
from statistics import median

from .b001_extract import (compact, encloses, lines_by_row, normalize, pixels,
                           recognize, status_mark, ExtractionFailure)


def _ruled_layers(rows):
    """Find complete top and bottom rules with the same horizontal extent and thickness."""
    bands = {}
    for y, row in enumerate(rows):
        for run in re.finditer(rb"([\x00-\xa8])\1{39,}", row):
            bands.setdefault((*run.span(), run[1][0]), []).append(y)
    layers = []
    for (left,right,edge), ys in bands.items():
        ends = [i for i in range(1,len(ys)) if ys[i] != ys[i-1]+1]
        if len(ends) != 1:
            continue
        thickness = ends[0]
        top,bottom = ys[0],ys[-1]+1
        if (2 <= thickness <= 8 and len(ys)==2*thickness
                and min(right-left,bottom-top)>8*thickness and left>0 and top>0
                and right<len(rows[0]) and bottom<len(rows)):
            fill = rows[top+thickness][left+thickness]
            if fill-edge>=25:
                layers.append(([left,top,right,bottom],thickness,edge,fill))
    return sorted(layers, key=lambda layer: layer[0][1])


def overlapping_tag(rows, ocr, local_ocr, frame, header, caption):
    """A superimposed card, with a visible tether anchored to a different surface."""
    from .r035 import opaque_patch
    width,height=ocr["width"],ocr["height"]
    layers=_ruled_layers(rows)
    if len(layers)!=3:
        return
    body,panel,tag=[layer[0] for layer in layers]
    left,top,right,bottom=tag
    if (not encloses(body,panel) or not encloses(body,pixels(header,width,height))
            or not encloses(tag,pixels(caption,width,height)) or not encloses(tag,frame)
            or max(abs(a-b) for a,b in zip(tag,frame))>layers[2][1]
            or not (panel[0]<left<panel[2]<right and panel[1]<top<bottom<panel[3])):
        return
    edge=layers[-1][1]
    if opaque_patch(rows,[left+edge,top+edge,right-edge,bottom-edge]):
        return
    word_boxes=[]
    for view,(dx,dy),scale in ((ocr,(0,0),1),(local_ocr,frame[:2],2)):
        for line in view["lines"]:
            for word in line["words"]:
                x,y,w,h=word["rect"]
                word_boxes.append((round(dx+x/scale)-2,round(dy+y/scale)-2,
                                   round(dx+(x+w)/scale)+3,round(dy+(y+h)/scale)+3))
    # Reconstruct the three physical surfaces in their observed stacking order.
    # Outside the known text, each changed pixel must be part of the same narrow cord.
    bands={}
    crossings=set()
    for y,raw in enumerate(rows):
        expected=bytearray([rows[0][0]])*width
        for (x0,y0,x1,y1),thickness,outline,fill in layers:
            if y0<=y<y1:
                expected[x0:x1]=bytes([outline])*(x1-x0)
                if y0+thickness<=y<y1-thickness:
                    expected[x0+thickness:x1-thickness]=bytes([fill])*(x1-x0-2*thickness)
        visible=bytearray(raw)
        for x0,y0,x1,y1 in word_boxes:
            if y0<=y<y1:
                x0,x1=max(x0,0),min(x1,width)
                visible[x0:x1]=expected[x0:x1]
        if visible==expected:
            continue
        changes=[x for x in range(width) if visible[x]!=expected[x]]
        a,b=changes[0],changes[-1]+1
        if y>bottom or b>left or b-a>min(width,height)//15 or any(v>100 for v in visible[a:b]):
            return
        bands[y]=(a,b)
    if not bands:
        return
    first,last=min(bands),max(bands)
    if not (body[1]<first<panel[1] and top<=last<bottom
            and last-first>max(20,(bottom-top)//2)):
        return
    stroke=median([b-a for a,b in bands.values()])
    if not 2<=stroke<=12:
        return
    # A sideways bend can span more columns per scanline than the stem. Count
    # it as a terminal only where the connected ink actually meets the tag.
    terminal_start=max(top,last-int(2*stroke)+1)
    contacts=[y for y,(a,b) in bands.items()
              if top<=y<bottom and b==left and rows[y][left]==layers[-1][2]]
    if contacts and (max(contacts)<terminal_start or max(contacts)-min(contacts)+1!=len(contacts)):
        return
    head=[y for y,(a,b) in bands.items() if b-a>stroke+1 and not (contacts and y>=terminal_start)]
    peak=max((bands[y][1]-bands[y][0] for y in head),default=0)
    if (not 2*stroke<=peak<=6*stroke or not head or max(head)>=first+2*peak
            or max(head)-min(head)<stroke or max(head)-min(head)>2*peak):
        return
    head_bands=[bands[y] for y in range(first,max(head)+1) if y in bands]
    head_widths=[b-a for a,b in head_bands]
    if (not body[0]<min(a for a,b in head_bands)<max(b for a,b in head_bands)<body[2]
            or head_widths[0]>=peak-1 or head_widths[-1]>=peak-1
            or max(head_widths[:2])==peak or max(head_widths[-2:])==peak):
        return
    for y in range(first+1,last+1):
        if y not in bands:
            # Only a verified underlying panel rule can conceal cord pixels.
            if not panel[1]<=y<panel[1]+layers[1][1]:
                return
            crossings.add(y)
            continue
        prev=y-1
        while prev in crossings:
            prev-=1
        if prev not in bands:
            return
        a,b=bands[y]
        pa,pb=bands[prev]
        if contacts and y>=terminal_start:
            if b-a>3*stroke or max(a,pa)>=min(b,pb):
                return
        elif abs((a+b)-(pa+pb))>2*(y-prev+1) or a>pb or pa>b:
            return
        if y>prev+1:
            x0,x1=max(a,pa),min(b,pb)
            if x0>=x1 or any(max(rows[j][x0:x1])>100 for j in range(prev+1,y)):
                return
    gap=left-max(b for y,(a,b) in bands.items() if terminal_start<=y<=last)
    if any(b>left-gap for y,(a,b) in bands.items() if top<=y<terminal_start):
        return
    if gap<0 or gap>stroke:
        return
    extent=[min(a for a,b in bands.values()),first,left+edge,last+1]
    return dict(carrier="fixed_tag",basis="anchored_tether_touches_tag_outline" if contacts
                else "visible_tether_ends_short_of_tag",alignment_gap_px=gap,
                package_bbox=normalize(body,width,height),label_bbox=normalize(tag,width,height),
                relation_bbox=normalize(extent,width,height),caption_bbox=caption)


def panel_at(rows, anchor):
    x,y,r,b = anchor
    width,height = len(rows[0]),len(rows)
    # A uniform horizontal run just outside the caption proposes the two sides.
    # Verify all four edges independently, including contrast immediately outside.
    for scan in (y-2,b+2,y-5,b+5):
        if not 1 <= scan < height-1:
            continue
        row=rows[scan]
        shade=row[x]
        swatch=bytes([shade])
        left=len(row[:x+1].rstrip(swatch))
        right=width-len(row[x:].lstrip(swatch))
        if shade<185 or not (1<=left<x<r<right<width-1):
            continue
        def sides(line):
            return (line[left]==line[right-1]==shade and
                    abs(line[left-1]-shade)>=12 and abs(line[right]-shade)>=12)
        top,end=scan,scan+1
        while top>0 and sides(rows[top-1]):top-=1
        while end<height and sides(rows[end]):end+=1
        if not (1<=top<y<b<end<height and end-top>=2*(b-y)):
            continue
        if any(rows[j][left:right]!=swatch*(right-left) for j in (top,end-1)):
            continue
        if any(abs(col-shade)<12 for j in (top-1,end) for col in rows[j][left:right]):
            continue
        return (left,top,right,end)


def visible_box_planes(rows, panel):
    """Localize a flat-shaded lid with parallel diagonal sides and a side beside the panel."""
    left,top,right,bottom=panel
    w,h=len(rows[0]),len(rows)
    runs=re.compile(rb"([\x00-\xff])\1{%d,}" % max(40,right-left))
    track=[]
    for y in range(1,top):
        spans=[(m.start(),m.end(),m[0][0]) for m in runs.finditer(rows[y])
               if 2<m.start()<right and left<m.end()<w-2]
        if len(spans)!=1:
            track=[]
            continue
        a,b,shade=spans[0]
        if track and (shade!=track[-1][3] or abs(a-track[-1][1])>8 or abs(b-track[-1][2])>8):
            track=[]
        track.append((y,a,b,shade))
        if len(track)<12 or rows[y+1][(a+b)//2]==shade:continue
        sy,sa,sb,_=track[0]
        delta=sa-a
        if not (12<delta and abs((sb-b)-delta)<max(8,delta/8) and a<left<right<b):continue
        if any(abs(ax-(sa-delta*(yy-sy)/(y-sy)))>5 or abs(bx-(sb-(sb-b)*(yy-sy)/(y-sy)))>5
               for yy,ax,bx,_ in track):continue
        # The side face must continue next to the label; cropping the lid or the side defeats this test.
        if sy<=2 or sb>=w-3 or rows[sy-1][(sa+sb)//2]==shade:continue
        margin=min(12,(left-a)//2,(b-right)//2,delta//3)
        if margin<4:continue
        for py in (top,(top+bottom)//2,bottom):
            line=rows[py]
            if not (line[a+margin]==line[b-margin] and abs(line[b-margin]-line[b+margin])>=12
                    and line[b+margin]==line[sb-margin] and abs(line[sb-margin]-line[sb+margin])>=12):
                break
        else:
            return {"lid_points_px":[[sa,sy],[sb,sy],[b,y],[a,y]],
                    "observed_front_band_px":[a,y+1,b,bottom],"basis":"sloping_lid_and_adjacent_side"}


def inspect(data,material,ocr,rows):
    w,h=ocr["width"],ocr["height"]
    measured=[(compact(raw),pixels(box,w,h)) for raw,box in lines_by_row(ocr)]
    titles=("独立说明卡","随箱附件","独立附件")
    anchors=[]
    for line in ocr["lines"]:
        if any(t in compact(line["text"]) for t in titles):
            fragment=dict(ocr,lines=[line])
            anchors.extend(pixels(box,w,h) for _,box in lines_by_row(fragment))
    if len(anchors)!=1:
        return
    card=panel_at(rows,anchors[0])
    if not card:return
    try:
        second=recognize(data,material,card)
    except ExtractionFailure:
        return
    if sum(any(t in compact(raw) for t in titles) for raw,_ in lines_by_row(second))!=1:
        return
    regions={}
    for text,box in measured:
        if not re.match(r"^(?:型号|材料编号)",text):
            continue
        region=card if encloses(card,box) else panel_at(rows,box)
        if not region:continue
        if region!=card and not (region[2]<=card[0] or card[2]<=region[0] or region[3]<=card[1] or card[3]<=region[1]):
            continue
        regions.setdefault(region,[]).append(dict(ocr=text,box=normalize(box,w,h)))
    return dict(source=material["material_id"],page_index=material["page_index"],
                attachment_box=normalize(card,w,h),regions=[
                    dict(box=normalize(rect,w,h),location="attachment" if rect==card else "separate_panel",
                         box_planes=visible_box_planes(rows,rect) if rect!=card else None,fields=fields,explicit_status=[status_mark(t) for t,b in measured if encloses(rect,b) and status_mark(t)])
                    for rect,fields in regions.items()])




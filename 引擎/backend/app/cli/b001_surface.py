"""Localize closed, flat panels on a packaging photo. These are observations only."""
import re

from .b001_extract import (compact, encloses, lines_by_row, normalize, pixels,
                           recognize, status_mark, ExtractionFailure)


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




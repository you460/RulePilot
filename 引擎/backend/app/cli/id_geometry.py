"""Copied offline geometry primitives from the sealed R016 visibility probe."""
import re
from collections import Counter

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

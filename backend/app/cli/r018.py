"""Locate paired language fields on the same bounded packaging label."""
import re

from app.rules.r018 import BilingualPage, NameField
from .b001_extract import normalize, pixel_rows, recognize
from .id_geometry import align_text, anchors, contains, expand, frames, ink_bbox, meet, occlusion, tokens, union

NAMES=('产品名称','Product Name')
def marks(ocr,scale,s):
    if s!='Product Name':return anchors(ocr,scale,s)
    found=[]
    for line in ocr['lines']:
        ws=tokens({'lines':[line]},scale)
        for i,v in enumerate(ws):
            if v['text']==s:found.append(v['box'])
            if v['text']=='Product' and i+1<len(ws) and ws[i+1]['text']=='Name':
                found.append(union([v['box'],ws[i+1]['box']]))
    return found
def observe(data,m):
    o=recognize(data,m);pixels=pixel_rows(o);w,h=o['width'],o['height']
    s=recognize(data,m,[0,0,w,h]);log=dict(native=o,double=s,size=[w,h],fields={n:dict(state='unknown') for n in NAMES},edition=[])
    def stop(why):log['diagnostic']=why;return log
    candidates={}
    for name in (*NAMES,'双语版','中文版','英文版','商品资料','包装正面'):
        candidates[name]=[]
        for bitmap,k in [(s,2),(o,1)]:
            for box in marks(bitmap,k,name):
                ink=align_text(pixels,box)
                if ink and not any(meet(ink,prev) for prev in candidates[name]):candidates[name].append(ink)
    log['caption_candidates']=candidates
    if len(candidates['包装正面'])!=1:return stop('包装正面标识不能唯一定位')
    shell=frames(pixels,candidates['包装正面'][0])
    if not shell:return stop('包装四边未闭合，检查范围不完整')
    package=shell[0];log['package']=package
    located={n:[b for b in bs if contains(package,b)] for n,bs in candidates.items()}
    anchors_here=[b for n in (*NAMES,'双语版','中文版','英文版','商品资料') for b in located[n]]
    if not anchors_here:return stop('没有可定位的标签锚点')
    inner=[b for b in frames(pixels,anchors_here[0]) if b!=package and contains(package,b) and all(contains(b,v) for v in anchors_here)]
    if len(inner)!=1:return stop('未找到唯一完整的共同标签框')
    label=inner[0];log['label']=label
    log['edition']=[dict(text=n,box=b) for n in ('双语版','中文版','英文版') for b in located[n] if contains(label,b)]
    if any(len(located[n])>1 for n in NAMES):return stop('同名栏出现多次')
    if any(any(b!=label and contains(label,b) for b in frames(pixels,v)) for n in NAMES for v in located[n]):
        return stop('字段分处独立子框，不能确认属于同一记录')
    if all(located[n] for n in NAMES):
        a,b=[located[n][0] for n in NAMES]
        if min(a[3],b[3])>max(a[1],b[1]):return stop('两个字段同行，取值范围未获确认')
    masks=[expand(b,3) for n in ('双语版','中文版','英文版','商品资料') for b in located[n]]
    for n in NAMES:
        field=log['fields'][n]
        if not located[n]:continue
        cap=located[n][0];height=cap[3]-cap[1]
        lane=[cap[2]+1,max(label[1]+2,cap[1]-height),label[2]-2,min(label[3]-2,cap[3]+height)]
        if lane[0]>=lane[2]:continue
        field.update(caption=cap,lane=lane)
        masks.extend([expand(cap,2),lane]);ink=ink_bbox(pixels,lane);field['ink']=ink
        reads=[]
        for bitmap,k in [(o,1),(s,2)]:
            words=sorted((t for t in tokens(bitmap,k) if contains(expand(lane,1),t['box'])),key=lambda t:t['box'][0])
            reads.append(words)
        field['reads']=reads
        if ink is None:
            low=min(min(r[lane[0]:lane[2]]) for r in pixels[lane[1]:lane[3]])
            field['min_brightness']=low
            if low>=240 and not any(reads):field.update(state='empty',basis='完整栏名右侧为连续亮底且双读无词')
            continue
        patch=occlusion(pixels,ink)
        if patch:
            field.update(state='occluded',basis='值区存在有界斜纹遮挡，底层内容未知',patch=patch);continue
        if all(words and any(ch.isalnum() for t in words for ch in t['text']) and
               contains(expand(union([t['box'] for t in words]),5),ink) for words in reads):
            field.update(state='nonempty',basis='两尺度均读到文字且对应墨迹；仅确认非空')
    extra=[]
    for y in range(label[1]+2,label[3]-2):
        row=bytearray(pixels[y])
        for x,t,r,b in masks:
            if t<=y<b:row[x:r]=b'\xff'*(r-x)
        for m_ in re.finditer(rb'[\x00-\xaf]{2,}',row[label[0]+2:label[2]-2]):
            extra.append([label[0]+2+m_.start(),y,label[0]+2+m_.end(),y+1])
    log['unassigned_ink']=union(extra) if extra else None
    for n in NAMES:
        field=log['fields'][n]
        if not located[n] and not extra:
            field.update(state='absent',inspection=label,basis='闭合标签全范围检查后，缺该栏名且没有未归属墨迹')
        elif extra and field['state'] in ('empty','unknown'):
            field.update(state='unknown',basis='标签上尚有无法归属的印迹，不能确认空白或缺栏')
    return log

def refine(data,material,log):
    fields=log['fields']
    for field,peer in ((fields[n],fields[p]) for n,p in (NAMES,NAMES[::-1])):
        ink=field.get('ink')
        if field['state'] not in ('nonempty','unknown') or not ink or not field.get('lane'):
            continue
        cap=field['caption']
        height=cap[3]-cap[1]
        other=peer.get('ink')
        if other and ink[0]>other[0]+height:
            field.update(state='unknown',basis='本行墨迹偏离另一栏值的起始列，归属未知')
            continue
        if field['state']=='nonempty' or log.get('unassigned_ink'):
            continue
        lane=field['lane']
        # Pad around visible glyphs while staying in the identified value lane.
        pad=height
        crop=[max(lane[0],ink[0]-pad),max(lane[1],ink[1]-pad),
              min(lane[2],ink[2]+pad),min(lane[3],ink[3]+pad)]
        raw=recognize(data,material,crop)
        mapped=[]
        for word in tokens(raw,2):
            mapped.append(dict(text=word['text'],box=[v+crop[i%2] for i,v in enumerate(word['box'])]))
        field['local']=dict(crop=crop,scale=2,raw=raw,source_words=mapped)
        if not mapped or not other:
            field['basis']='缺少局部文字或同标签另一行的值列位置佐证'
            continue
        native=field['reads'][0]
        def literal(words):return ''.join(w['text'] for w in words).replace(' ','')
        value=literal(mapped)
        aligned=abs(ink[0]-other[0])<=height and ink[1]<cap[3] and ink[3]>cap[1]
        coverage=contains(expand(union([w['box'] for w in mapped]),4),ink)
        if aligned and coverage and value.isalnum() and value==literal(native):
            field.update(state='nonempty',basis='同行栏名、同标签值列对齐，局部与原尺寸读数一致且覆盖墨迹')
        else:field['basis']='局部与原尺寸文字、墨迹覆盖或值列归属证据不足'


def inspect_page(data, material, log):
    observation = observe(data, material)
    refine(data, material, observation)
    for read in ("native", "double"):
        observation[read].pop("raster", None)
    log.update(observation)
    width, height = observation["size"]
    def source(box):
        out = dict(material_id=material["material_id"], page_index=material["page_index"])
        if box:
            out["bbox"] = normalize(box, width, height)
        return out
    fields = []
    for name, field in observation["fields"].items():
        box = field.get("ink") or field.get("lane") or field.get("inspection") or observation.get("label")
        fields.append(NameField(name=name, state=field["state"], source=source(box),
                                basis=field.get("basis", observation.get("diagnostic", "字段位置或读数未核清"))))
    return BilingualPage(source=source(observation.get("label")), fields=fields,
                         editions=[e["text"] for e in observation["edition"]],
                         localized=bool(observation.get("label")))

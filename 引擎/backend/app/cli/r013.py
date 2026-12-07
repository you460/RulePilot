"""Single packaging material ID line; original-page geometry gates the literal."""
import re

from app.rules.r013 import IdField
from .b001_extract import normalize, number_reading, pixel_rows, recognize
from .r041 import glyphs
from .r050 import decode
from .id_geometry import align_text, anchors, contains, expand, frames, ink_bbox, occlusion, tokens, union


def inspect_page(data, material, log):
    native=recognize(data,material)
    rows=pixel_rows(native)
    width,height=native['width'],native['height']
    enlarged=recognize(data,material,[0,0,width,height])
    log.update(size=[width,height],native={k:v for k,v in native.items() if k!='raster'},enlarged=enlarged)
    def fact(basis,box=None,value=None,invalid_structure=False):
        source={k:material[k] for k in ('material_id','page_index')}
        if box:source['bbox']=normalize(box,width,height)
        log.update(basis=basis,value=value)
        return IdField(source=source,basis=basis,value=value,invalid_structure=invalid_structure)
    def locate(key):
        for o,k in [(enlarged,2),(native,1)]:
            boxes=anchors(o,k,key)
            if boxes:return [align_text(rows,b) for b in boxes]
        return []
    headers=locate('包装正面');caps=locate('材料编号')
    if len(headers)!=1 or len(caps)!=1 or not all(headers+caps):
        return fact('包装正面或材料编号栏名未唯一定位')
    cap=caps[0];pack=frames(rows,headers[0]);labels=frames(rows,cap)
    if not pack or not labels or pack[0]==labels[0] or not contains(pack[0],labels[0]):
        return fact('包装及标签检查范围未闭合',cap)
    frame=labels[0];h=cap[3]-cap[1]
    lane=[cap[2]+2,max(frame[1]+2,cap[1]-h//2),frame[2]-2,min(frame[3]-2,cap[3]+h//2)]
    log.update(package=pack[0],label=frame,caption=cap,lane=lane)
    ink=ink_bbox(rows,lane)
    if not ink:
        if min(min(row[lane[0]:lane[2]]) for row in rows[lane[1]:lane[3]])>=240:
            return fact('栏名已定位，闭合标签内完整同行值区清晰空白',lane,'')
        return fact('值区底色未核清',lane)
    log['ink']=ink
    if occlusion(rows,ink):return fact('材料编号值区可见斜纹遮挡，原字未知',ink)
    if min(cap[3],ink[3])<=max(cap[1],ink[1]):return fact('墨迹与栏名的归属不明确',ink)
    crop=[max(lane[0],ink[0]-h),lane[1],min(lane[2],ink[2]+h),lane[3]]
    local=recognize(data,material,crop)
    log.update(crop=crop,local=local)
    def words(ocr,scale,dx=0,dy=0):
        found=[]
        for word in tokens(ocr,scale):
            b=[v+(dx if i%2==0 else dy) for i,v in enumerate(word['box'])]
            if contains(expand(lane,1),b):found.append(dict(text=word['text'],box=b))
        return sorted(found,key=lambda t:t['box'][0])
    pagewords=words(native,1)
    if not pagewords:pagewords=words(enlarged,2)
    localwords=words(local,2,crop[0],crop[1])
    pair=[pagewords,localwords]
    log['words']=pair
    log['raw_values']=[' '.join(t['text'] for t in group) for group in pair]
    for group in pair:
        if not group or not contains(expand(union([t['box'] for t in group]),4),ink):
            return fact('整页与局部未同时覆盖完整值区',ink)
    bbox=normalize(ink,width,height)
    proof=number_reading('material_number',dict(text=log['raw_values'][0],bbox=bbox),
                         dict(text=log['raw_values'][1]),rows,width,height)
    log['proof']=proof
    value=proof.get('value')
    if value is None:
        shapes=[b for b,_ in glyphs(rows,expand(ink,4))]
        if shapes and all(group[0]["text"].startswith("q") for group in pair):
            if decode(rows,shapes[0],[],log.setdefault("prefix_glyph",[]))=="q":
                return fact("两次读数与原图字符模板均确认首字符为小写 q。",ink,invalid_structure=True)
        if len(shapes)==11 and all(len(group)==2 for group in pair):
            left,right=pair[0]
            n=len(left["text"])
            if (0<n<len(shapes) and all(len(group[0]["text"])==n and
                    sum(len(w["text"]) for w in group)==len(shapes) for group in pair)):
                gap=shapes[n][0]-shapes[n-1][2]
                glyph_height=max(b[3]-b[1] for b in shapes)
                others=[b[0]-a[2] for j,(a,b) in enumerate(zip(shapes,shapes[1:]),1) if j!=n]
                if gap>=.45*glyph_height and gap>=2*max(others,default=0) and all(
                        abs(group[0]["box"][2]-shapes[n-1][2])<=3 and
                        abs(group[1]["box"][0]-shapes[n][0])<=3 for group in pair):
                    log["internal_space_px"]=gap
                    return fact("双读词界与原图同一显著内部空格对应，其他字符毋须补写。",ink,invalid_structure=True)
    if value is None:return fact('双读或原图字形无法确认完整编号：'+proof.get('issue','unknown'),ink)
    # The general helper permits a preceding key. This crop is value-only: account for every glyph.
    x,y,r,b=ink
    cols=bytes(any(row[col]<135 for row in rows[y:b]) for col in range(x,r))
    spans=list(re.finditer(b'\x01+',cols))
    if len(spans)!=len(value):return fact('值区存在未解释墨迹或合并字形',ink)
    if re.fullmatch(r"QLAB-[0-9]{6}",value):
        boxes=[bb for bb,_ in glyphs(rows,expand(ink,4))]
        if len(boxes)==len(value):
            for c,bb in zip(value[5:],boxes[5:]):
                if c in "01":
                    alternate=decode(rows,bb,[],log.setdefault("round_glyphs",[]))
                    if alternate in ("O","o","I","l"):
                        return fact("数字区 OCR 读数与独立模板识别的字母冲突。",bb)
    return fact('包装材料编号双读取值，原图核对分隔符、字距和字形数量',ink,value)


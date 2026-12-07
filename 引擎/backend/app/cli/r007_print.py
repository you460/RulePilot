from pathlib import Path
import json,os,subprocess,re
from itertools import groupby
w=Path(__file__).resolve().parent
def groups(lo,hi,occupied):
    return [list(run) for yes,run in groupby(range(lo,hi),occupied) if yes]
def value_crop(data,rows,ink,log):
    x,y,right,bottom=ink
    height=bottom-y
    spans=groups(x,right,lambda i:any(row[i]<145 for row in rows[y:bottom]))
    colons=[]
    for i,cols in enumerate(spans):
        if i<1 or i+1>=len(spans) or len(cols)>height/4:continue
        runs=groups(y,bottom,lambda j:min(rows[j][cols[0]:cols[-1]+1])<145)
        if len(runs)==2 and all(1<=len(run)<=len(cols)+2 for run in runs) and spans[i+1][0]-cols[-1]>=height/4:
            colons.append((cols[-1],spans[i+1][0]))
    log['delimiter_count']=len(colons)
    if len(colons)!=1:return None
    last,start=colons[0]
    margin=max(4,height//3);left=(last+start)//2;top=max(0,y-margin)
    rect=(left,top,min(len(rows[0]),right+margin)-left,min(len(rows),bottom+margin)-top)
    log['value_crop']=rect
    return rect

def match_print(data,rows,ink,readings,log):
    rect=value_crop(data,rows,ink,log)
    if not rect:return None
    from unicodedata import normalize
    choices=list(dict.fromkeys(''.join(normalize('NFKC',v).split()) for v in readings))
    valid=[v for v in choices if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{1,23}',v)]
    if not valid:return None
    first=valid[0]
    other=next((v for v in choices if v!=first),'')
    if not other or len(other)>24:return None
    # Score only a bounded value crop, excluding the key and all page metadata.
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    result=subprocess.run([str(exe),'-NoProfile','-File',str(w/'r007_print.ps1'),*map(str,rect),first,other],input=data,capture_output=True,timeout=60)
    if result.returncode:return None
    a=json.loads(result.stdout); scores={first:max(t['ocr'] for t in a),other:max(t['declared'] for t in a)}
    log['ink_scores']=scores
    best=max(scores,key=scores.get)
    if best in valid and scores[best]>=.94 and max(scores.values())-min(scores.values())>=.08:return best

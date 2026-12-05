"""Reposition four printed YaHei glyphs in an existing package fixture, then run real OCR."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.cli.f09_spec import glyphs,inspect_page,pixel_rows,recognize
from app.rules.r052 import evaluate

root=Path(__file__).resolve().parents[1]/"runtime/f09-spec"
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
proof_png=out/"proof.png"
subprocess.run(["pwsh","-NoProfile","-File",str(Path(__file__).with_name("f09_spec_dash.ps1")),str(proof_png.resolve())],check=True)
task=json.loads((root/"inputs/tasks.jsonl").read_bytes().splitlines()[-2])
pkg,cert=task["materials"]
data=proof_png.read_bytes()
log={}
proof=inspect_page(data,cert,log)
raster=pixel_rows(recognize(data,cert))
l,t,r,b=log["paired_cells"][1]["spec_px"]
boxes=[box for box,_ in glyphs(raster,[l-6,t-6,r+6,b+6])]
assert len(boxes)==4 and b-t==26
base=pixel_rows(recognize((root/"inputs"/pkg["relative_path"]).read_bytes(),pkg))

def chunk(tag,body):
    return struct.pack(">I",len(body))+tag+body+struct.pack(">I",zlib.crc32(tag+body))

def package(gaps):
    page=[bytearray(row) for row in base]
    for y in range(182,270):
        page[y][366:860]=b"\xff"*494
    x=378
    for i,box in enumerate(boxes):
        a,top,end,bot=box
        for y in range(top,bot):
            page[212+y-t][x:x+end-a]=raster[y][a:end]
        x+=end-a+(gaps[i] if i<len(gaps) else 0)
    head=struct.pack(">IIBBBBB",len(page[0]),len(page),8,0,0,0,0)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",head)+chunk(b"IDAT",zlib.compress(b"".join(b"\x00"+row for row in page)))+chunk(b"IEND",b"")

records=[]
for gaps,desired in [((6,16,6),"46 mm"),((7,16,6),"46 mm"),((16,16,6),"4 6 mm"),((7,6,6),"46mm")]:
    png=package(gaps)
    name="gap-"+"-".join(map(str,gaps))+".png"
    (out/name).write_bytes(png)
    log={}
    fact=inspect_page(png,pkg,log)
    actual=[e.value for e in fact.entries if e.kind=="spec"]
    assert actual==[desired],(name,actual,log.get("crop"))
    results=[]
    for target in ("BT-584","KR-573"):
        task["metadata"]["declared_model"]=target
        result=evaluate(task,[fact,proof])
        assert result["label"]==("pass" if target=="BT-584" and desired=="46 mm" else "reject"),result
        results.append(result)
    records.append(dict(png=name,gaps_px=gaps,height_px=26,package=actual,results=results))
(out/"results.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),"utf8")
print("4 images, 8 comparisons passed")

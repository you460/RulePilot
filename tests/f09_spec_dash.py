"""Replay a fresh YaHei certificate, then isolate the one-token disagreement on its real pixels."""
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.cli.f09_spec import glyph_value,inspect_page,pixel_rows,recognize
from app.rules.r052 import evaluate
from app.rules.b001_normalization import normalize_model

root=Path(__file__).resolve().parents[1]/"runtime/f09-spec"
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
png=out/"proof.png"
subprocess.run(["pwsh","-NoProfile","-File",str(Path(__file__).with_suffix(".ps1")),str(png.resolve())],check=True)
data=png.read_bytes()
m={"material_id":"m1","page_index":1,"role":"certificate_pages"}
log={}
proof=inspect_page(data,m,log)
print([(e.value,e.other) for e in proof.entries],flush=True)
pairs=log.get("paired_cells",[])
assert [(p["model"],p["spec"]) for p in pairs]==[("KR-573","38 mm"),("BT-584","46 mm")],log.get("crop")
rows=pixel_rows(recognize(data,m))
checks=[]
for p in pairs:
    model=p["model"]
    box=p["model_px"]
    short=model[:2]+"巧"+model[4:]
    long=model.replace("-","一")
    audit={}
    assert glyph_value(rows,(short,box),(long,box),True,audit)[0]==model
    assert glyph_value(rows,(short,box),(long.replace("5","6"),box),True,{}) is None
    for left,right in [("O","0"),("I","1")]:
        assert glyph_value(rows,(left+short[1:],box),(right+long[1:],box),True,{}) is None
        assert normalize_model(left)!=normalize_model(right)
    checks.append(dict(model=model,simulated_reads=[short,long],validation=audit))
outcomes=[]
tasks=[json.loads(s) for s in (root/"inputs/tasks.jsonl").read_bytes().splitlines()]
for task,want in zip(tasks[-3:-1],["pass","reject"],strict=True):
    task["metadata"]["declared_model"]="KR-573"
    pkg=task["materials"][0]
    package=inspect_page((root/"inputs"/pkg["relative_path"]).read_bytes(),pkg,{})
    result=evaluate(task,[package,proof])
    assert result["label"]==want,result
    outcomes.append(result)
(out/"result.json").write_text(json.dumps(dict(proof=proof.model_dump(),ocr=log,checks=checks,outcomes=outcomes),ensure_ascii=False,indent=2),"utf8")
print("2 mappings, 2 rule outcomes and all disagreement checks passed")

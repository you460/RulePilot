"""Move one printed number across the only package frame and compare source references."""
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.cli.f10_boundary import inspect_page
from app.rules.r057 import evaluate

out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
subprocess.run(["pwsh","-NoProfile","-File",str(Path(__file__).with_suffix(".ps1")),str(out.resolve())],check=True)
m=dict(material_id="view",page_index=1,role="package_photos")
task=dict(metadata={"required_faces":["front"]},materials=[m],rule_id="R057",rule_version="3.0")
rows=[]
for name,label in [("inside","pass"),("outside","ambiguous")]:
    log={}
    fact=inspect_page((out/(name+".png")).read_bytes(),m,log)
    result=evaluate(task,[fact])
    rows.append(dict(position=name,result=result,fact=fact.model_dump(exclude_none=True),log=log))
(out/"position.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),"utf8")
assert [r["result"]["label"] for r in rows]==["pass","ambiguous"]
assert rows[0]["fact"]["surfaces"][0]["number_region"]["bbox"][3]<444/710
assert all(s["number"]!="present" for s in rows[1]["fact"]["surfaces"])
print("2/2; only inside number verified")

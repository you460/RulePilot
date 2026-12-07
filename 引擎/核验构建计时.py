"""核验本次工作区全量构建的 60 条进阶计时。参数为 work/artifacts。"""
import csv
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

def verify(root):
    root = Path(root).resolve()
    side = root.with_name(root.name + ".timing")
    trace = json.loads((side/"build_info.json").read_bytes())
    inventory = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob("*") if p.is_file()}
    digest = hashlib.sha256(json.dumps(inventory,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    ids = [f"R{i:03}" for i in range(1,61)]
    if trace["root_sha256"] != digest or trace["measured_rules"] != ids:
        raise ValueError("需使用当前全量构建的 60 条原始计时")
    with (side/"ledger.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if [r["rule_id"] for r in rows] != ids:
        raise ValueError("进阶台账成员错误")
    for row in rows:
        rid=row["rule_id"]
        record=trace["construction_records"][rid]
        intervals=record["intervals_ns"]
        prefix=record["path"]+"/"
        files=sorted(k[len(prefix):] for k in inventory if k.startswith(prefix))
        if ([e[:2] for e in intervals] != [["plan",""]]+[["write",n] for n in files] or len(files)!=8
                or any(b<=a for _,_,a,b in intervals)
                or any(left[3]>right[2] for left,right in zip(intervals,intervals[1:]))
                or sum(b-a for _,_,a,b in intervals)!=Decimal(row["build_seconds"])*1_000_000_000
                or record["build_seconds"]!=row["build_seconds"] or record["rule_version"]!=row["rule_version"]
                or record["root_sha256"]!=digest or row["manual_edit_count"]!=""):
            raise ValueError("计时记录不符：" + rid)
    return dict(rules=len(rows),intervals=sum(len(x["intervals_ns"]) for x in trace["construction_records"].values()),root_sha256=digest)
if __name__=="__main__":
    if len(sys.argv)!=2:sys.exit("用法：python 核验构建计时.py <运行目录/work/artifacts>")
    print(json.dumps(verify(sys.argv[1]),ensure_ascii=False))

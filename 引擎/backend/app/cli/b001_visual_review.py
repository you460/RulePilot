"""Review complete package and certificate records when the local decision is unresolved."""
import json
import re
from statistics import median
import unicodedata
from pathlib import Path

from .qwen_gateway import cache_name, prompt_for
from .runtime import read_bytes


def corroborate(task, facts, observations, job):
    materials = task["materials"]
    if sorted(m["role"] for m in materials) != ["certificate_pages", "package_photos"]:
        return None
    if len(observations) != len(materials) or len(facts["materials"]) != len(materials):
        return None
    result = dict(materials=[], labels=[], certificates=[])
    for m, obs, original in zip(materials, observations, facts["materials"]):
        if obs.get("material") != m or original["access"] != "ok" or not obs.get("sha256"):
            return None
        model = job["vision_model"]
        key = cache_name(model, prompt_for("B001"), obs["sha256"])
        for mode, folder in (("loopback" if job.get("qwen_local_port") else "live", job.get("qwen_spool")), ("replay", job.get("qwen_cache"))):
            if folder and (Path(folder)/key).is_file():
                break
        else:
            return None
        try:
            rec = json.loads(read_bytes(Path(folder)/key))
            if rec["model"] != model or rec["image_sha256"] != obs["sha256"]:
                return None
            choice = rec["response"]["choices"][0]
            if choice["finish_reason"] != "stop":
                return None
            a = json.loads(choice["message"]["content"])
            if isinstance(a,list) and len(a)==1:
                a=a[0]
            if not isinstance(a,dict) or not add_record(result,m,original,a,obs):
                return None
        except (ValueError,KeyError,TypeError,IndexError):
            return None
        obs["vision"] = dict(model=model, mode=mode, cache_key=key[:-5], request_id=rec["response"].get("id"))
    return result


def local_field_agrees(observation, name, value, box):
    candidates = observation.get("fields", {}).get(name, [])
    if len(candidates) != 1:
        return False
    item = candidates[0]
    x0, y0, x1, y1 = item["bbox"]
    l, t, r, b = box
    intersection = max(0, min(r,x1)-max(l,x0)) * max(0, min(b,y1)-max(t,y0))
    if intersection <= 0 or intersection < 0.5 * (x1-x0) * (y1-y0):
        return False
    # Spaced CJK OCR can read the printed key delimiter and ASCII dash as
    # Chinese punctuation. Preserve other punctuation, digit order and case.
    text = "".join(unicodedata.normalize("NFKC", item["text"]).split())
    local = text.removeprefix(":").lstrip("．·.")
    observed = "".join(unicodedata.normalize("NFKC",value).split())
    return local == observed or (observed.isascii() and local.replace("一","-") == observed)


def add_record(result,m,original,a,obs):
    kind = a.get("kind")
    if (kind,m["role"]) not in (("outer_package","package_photos"),("certificate","certificate_pages")):
        return False
    if a.get("complete") is not True or a.get("voided") not in ("yes","no"):
        return False
    lines = ["".join(line["text"].upper().split())
             for line in obs.get("ocr", {}).get("lines", [])]
    if a["voided"] == "yes":
        if not any(line in {"作废", "已作废", "VOID", "VOIDED"} for line in lines):
            return False
    elif any("作废" in line or "VOID" in line for line in lines):
        return False
    package = kind == "outer_package"
    if package and a.get("printed") is not True:
        return False
    source = {k:m[k] for k in ("material_id","page_index")}
    content = "package" if package else "certificate"
    if original["content_kind"] not in (content,"unknown"):
        return False
    result["materials"].append(dict(original,content_kind=content,inspection="complete"))
    record = dict(record_id=m["material_id"],sources=[source],field_sources={},scope_complete=True,voided=a["voided"])
    keys = {"model":"model","number":"material_number"} if package else {
        "number":"material_number","covered":"covered_models","start":"start_date","end":"end_date"}
    # A model may consistently offset every row on the same page. Estimate
    # that offset from distinct named rows, then cite the local ink bounds.
    offsets = []
    for key, name in keys.items():
        local = obs.get("fields",{}).get(name,[])
        b = a["fields"][key]["box"]
        if len(local)==1 and isinstance(b,list) and len(b)==4 and all(type(n) in (int,float) for n in b):
            local_box = local[0]["bbox"]
            offsets.append((local_box[1]+local_box[3])/2 - (b[1]+b[3])/2000)
    dy = median(offsets) if len(offsets)>=3 else 0
    if abs(dy)>0.06:
        return False
    for key, name in keys.items():
        field=a["fields"][key]
        v,b=field["value"],field["box"]
        if not (isinstance(v,str) and v.strip() and isinstance(b,list) and len(b)==4
                and all(type(n) in (int,float) for n in b) and 0<=b[0]<b[2]<=1000 and 0<=b[1]<b[3]<=1000):
            return False
        bbox = [n/1000 for n in b]
        aligned=[bbox[0],bbox[1]+dy,bbox[2],bbox[3]+dy]
        if not local_field_agrees(obs, name, v, aligned):
            return False
        record["field_sources"][name]=[dict(source,bbox=obs["fields"][name][0]["bbox"])]
        if key=="covered":
            record[name+"_status"]="value"
            record[name]=[x.strip() for x in re.split("[、,，;；]",v) if x.strip()]
        else:
            record[name]=dict(status="value",value=v)
    if package:
        record.update(carrier=kind,printed_or_pasted=True,attachment="unknown",connection_visible=None)
    result["labels" if package else "certificates"].append(record)
    return True

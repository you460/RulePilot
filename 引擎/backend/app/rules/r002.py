"""Cover declared packaging faces using identifiable photographic views."""
from .f01_views import bound_views, cite, result

QUOTE = "任务申报 required_faces 中列出的每个包装检查面都须提交实拍图。明确少一面即判为 reject；同一张图可覆盖多个可辨认的检查面。"


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R002", "3.0"):
        raise ValueError("unsupported rule")
    required = task["metadata"].get("required_faces")
    declared = isinstance(required, list) and bool(required) and all(isinstance(v,str) and v.strip() for v in required)
    missing = set(required) if declared else set()
    possible = set()
    evidence = []
    for view, source, face_id in bound_views(task, facts):
        visible = {r.key for r in view.faces}
        conflict = bool(face_id and face_id not in visible)
        for reading in view.faces:
            evidence.append(cite(reading.source, f"可辨包装面 {reading.key}，图中文字 {reading.raw}，来源 {source}，申报面 {face_id}。", QUOTE))
        if not visible or conflict or not view.faces_complete:
            evidence.append(cite(view.source, f"来源 {source}，申报面 {face_id}，可辨面 {sorted(visible)}；面身份或范围须结合图像核对。", QUOTE))
        if source in ("design","render"):
            continue
        if source == "photo" and not conflict:
            missing.difference_update(visible)
        if conflict or not view.faces_complete:
            possible.update(required if declared else ())
        else:
            possible.update(visible)
    if not declared:
        return result("ambiguous","required_faces_unknown","已核对所附材料，但任务未给出规定检查面清单。",evidence)
    if not missing:
        return result("pass","faces_covered","每个规定检查面均有可定位的实拍证据。",evidence)
    absent = missing - possible
    if absent:
        return result("reject","face_missing",f"明确缺少规定面的实拍图：{sorted(absent)}。",evidence)
    return result("ambiguous","face_unconfirmed",f"尚不能核实这些面的实拍覆盖：{sorted(missing)}。",evidence)


def readiness():
    t = dict(rule_id="R002",rule_version="3.0",metadata={"required_faces":["front"]},materials=[])
    if evaluate(t,[])["label"] != "reject":
        raise ValueError("R002 readiness failed")

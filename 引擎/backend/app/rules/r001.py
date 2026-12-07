from .f01_boundary import evidence_and_context, precondition, result

QUOTE = "所有有外包装的商品，须提交一张可见包装主面四个边界的实拍图。未提交主视图，或明确裁去任一边界，判为 reject；遮挡导致不能确认边界时判为 ambiguous。"


def evaluate(task, facts):
    condition = precondition(task,"R001","has_outer_package",[])
    if condition:
        return condition
    evidence, pages = evidence_and_context(task, facts, QUOTE)
    statuses = set()
    for scene, info in pages:
        source = info.get("source_type")
        if source in ("design","render"):
            continue
        face = info.get("face_id")
        if scene.status == "other" and face != "front":
            continue
        if source != "photo" or face not in (None,"front") or scene.status == "other":
            statuses.add("unknown")
        else:
            statuses.add(scene.status)
    if "complete" in statuses:
        return result("pass","front_complete","同一张实拍图中包装主面四边均可定位。",evidence)
    if statuses - {"cut"}:
        return result("ambiguous","front_unconfirmed","提交视图的主面身份、来源或至少一处边界无法确认。",evidence)
    if "cut" in statuses:
        return result("reject","front_cut","已确认主面实拍图在图像边缘裁断，没有完整主面实拍图。",evidence)
    return result("reject","front_missing","提交材料中没有包装主面的实拍图。",evidence)


def readiness():
    task=dict(rule_id="R001",rule_version="3.0",metadata={"scenario":{"has_outer_package":True}},materials=[])
    if evaluate(task,[])["reason_code"]!="front_missing":
        raise ValueError("R001 readiness failed")

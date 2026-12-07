"""Check the source of actual variable-field evidence."""
from .f01_views import bound_views, cite, result

QUOTE = "批次号和序列号只能由实拍图作为本任务证据。若材料仅包含标为设计稿或渲染图的文件，判为 reject；文件来源类型未知判为 ambiguous。"


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R006", "3.0"):
        raise ValueError("unsupported rule")
    sources, fields, supported, potential = set(), set(), set(), set()
    unknown_photo = False
    evidence = []
    for view, source, _ in bound_views(task, facts):
        sources.add(source)
        evidence.append(cite(view.source, f"材料来源 {source}；已定位可变字段 {[r.key for r in view.fields]}。", QUOTE))
        if source == "photo" and not view.fields_complete:
            unknown_photo = True
        for reading in view.fields:
            fields.add(reading.key)
            evidence.append(cite(reading.source, f"{source} 中 {reading.key}：{reading.raw}；完整读数 {reading.value or '未确认'}。", QUOTE))
            if source == "photo":
                (supported if reading.value is not None else potential).add(reading.key)
    if sources and sources <= {"design","render"}:
        return result("reject","nonphoto_only","任务材料均标为设计稿或渲染图。",evidence)
    if sources - {"photo","design","render"}:
        return result("ambiguous","source_unknown","材料来源类型缺失或未知。",evidence)
    missing = fields - supported
    if missing - potential and not unknown_photo:
        return result("reject","field_without_photo",f"已定位字段 {sorted(missing-potential)} 缺少对应实拍证据。",evidence)
    if not fields or missing or unknown_photo:
        return result("ambiguous","field_unconfirmed","实际可变字段或对应实拍读数未能充分核对。",evidence)
    return result("pass","field_photo_confirmed",f"已定位的可变字段 {sorted(supported)} 均有可读实拍证据。",evidence)


def readiness():
    t = dict(rule_id="R006",rule_version="3.0",metadata={},materials=[])
    if evaluate(t,[])["label"] != "ambiguous":
        raise ValueError("R006 readiness failed")

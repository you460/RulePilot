from .b001_normalization import normalize_text
from .f10_boundary import observations,result

QUOTE="本条要求所有练习盒都在正面展示空心圆；本条另规定蓝色练习盒正面不得出现空心圆。两项为同级要求，未指定例外或优先级。"
BLUE={"蓝色","蓝盒","蓝色练习盒"}

def condition(metadata):
    meta=metadata if isinstance(metadata,dict) else {}
    scenario=meta.get("scenario")
    practice=scenario.get("is_practice_box") if isinstance(scenario,dict) else None
    if practice is False:
        return result("pass","rule_not_applicable","申报明确为非练习盒。",[],"not_applicable")
    if practice is not True:
        return result("ambiguous","practice_box_unknown","缺少明确的练习盒身份申报。",[],"unknown")
    color=meta.get("declared_color_name")
    if isinstance(color,str) and color in BLUE:
        return result("ambiguous","equal_priority_conflict","蓝色练习盒正面同时被要求展示和禁止展示空心圆。需澄清同级条款的优先级。",[])
    return None

def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R059","3.0"):
        raise ValueError("unsupported rule")
    decision=condition(task["metadata"])
    if decision is not None:
        return decision
    seen,ev=observations(task,facts,QUOTE)
    color=task["metadata"].get("declared_color_name")
    color=normalize_text(color) if isinstance(color,str) else ""
    if color in BLUE:
        return result("ambiguous","equal_priority_conflict","蓝色申报触发同级冲突，需澄清优先级。",ev)
    if color in {"","未知","unknown"}:
        return result("ambiguous","color_unknown","练习盒身份已确认，颜色申报不足，无法排除同级冲突。",ev)
    front=[s for s,c in seen if s.carrier=="package" and s.face in ("front",None)
           and c.get("face_id","front" if s.face=="front" else None)=="front"]
    if any(s.rings for s in front):
        return result("pass","front_ring_visible","非蓝色练习盒的正面有可定位空心圆。",ev)
    if front and all(s.marks_complete for s in front):
        return result("reject","front_ring_absent","非蓝色练习盒正面的完整可辨区域内未见空心圆。",ev)
    return result("ambiguous","front_unconfirmed","未取得足以判断正面空心圆的视图。",ev)

def readiness():
    if condition({"scenario":{"is_practice_box":True},"declared_color_name":"蓝色"})["label"]!="ambiguous":
        raise ValueError("R059 probe failed")

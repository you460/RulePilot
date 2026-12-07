"""Compare a badge and the printed model characters in a common group."""
from .f05_measure import HeightGroup, MeasurePage, cite, pages, result

QUOTE = "在指定标准正视图中，练习标志高度须不小于同组型号文字字符高度的 1.5 倍。恰好等于允许；透视或遮挡影响测量时判为 ambiguous。"


def evaluate(task, facts):
    contexts = task["metadata"].get("material_context")
    evidence, outcomes = [], []
    for material, page in pages(task, facts, "R030"):
        ctx = contexts.get(material["material_id"]) if isinstance(contexts, dict) else None
        if material["role"] != "package_photos" or not isinstance(ctx, dict) or ctx.get("is_standard_front_view") is not True:
            evidence.append(cite(page.source, "缺少该包装标准正视图的指定依据。", QUOTE))
            continue
        group = page.group
        if not group:
            evidence.append(cite(page.source, page.basis or "未取得同组清晰测量。", QUOTE))
            outcomes.append(None)
            continue
        evidence.append(cite(group.source, "标志和型号属于同一完整边界。", QUOTE))
        evidence.append(cite(group.badge, f"练习标志上下沿之间为 {group.badge_height} px。", QUOTE))
        for char in group.characters:
            evidence.append(cite(char, f"同组型号字符的可见墨迹高度 {group.character_height} px。", QUOTE))
        outcomes.append(2 * group.badge_height >= 3 * group.character_height)
    if False in outcomes:
        return result("reject", "badge_too_short", "练习标志低于同组型号字符高度的 1.5 倍。", evidence)
    if True in outcomes and None not in outcomes:
        return result("pass", "badge_height_met", "练习标志达到同组型号字符高度的 1.5 倍。", evidence)
    return result("ambiguous", "height_unconfirmed", "标准正视图或同组尺寸证据不足。", evidence)


def readiness():
    src = dict(material_id="probe", page_index=1)
    material = dict(src, role="package_photos")
    task = dict(rule_id="R030", rule_version="3.0", materials=[material],
                metadata=dict(material_context={"probe":dict(is_standard_front_view=True)}))
    for height, expected in ((30, "pass"), (29, "reject")):
        page = MeasurePage(source=src, group=HeightGroup(source=src, badge=src, characters=[src],
                                                        badge_height=height, character_height=20))
        if evaluate(task, [page])["label"] != expected:
            raise ValueError("R030 probe failed")

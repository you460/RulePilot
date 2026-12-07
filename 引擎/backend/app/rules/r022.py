"""Compare the declared size with the observed material-number carrier."""
from .f04_geometry import CarrierPage, check, cite, finish

QUOTE = "package_longest_edge_mm 小于 80 时，材料编号可位于固定附签；大于或等于 80 时须在外包装。尺寸缺失判为 ambiguous，不从照片估计。"


def evaluate(task, facts):
    check(task, "R022")
    mm = task["metadata"].get("package_longest_edge_mm")
    evidence, states = [], set()
    for page in facts:
        if page.number:
            cite(evidence, page.number, "材料编号字段已在同一边界内复读。", QUOTE)
            states.add(page.carrier)
        for key, region in page.regions.items():
            text = {"package_bbox":"外包装边界", "label_bbox":"编号所在标签边界",
                    "relation_bbox":"附签和包装之间的连接检查区"}[key]
            cite(evidence, region, text, QUOTE)
        if not page.number:
            cite(evidence, page.source, "该页未能定位材料编号载体。", QUOTE)
    if type(mm) not in (int, float) or mm <= 0:
        decision = ("ambiguous", "size_unknown", "包装最长边缺少有效申报值。")
    elif "package" in states or (mm < 80 and "attached" in states):
        decision = ("pass", "permitted_carrier", f"申报最长边 {mm} mm，编号位于允许的载体。")
    elif "detached" in states or (mm >= 80 and "attached" in states):
        decision = ("reject", "invalid_carrier", f"申报最长边 {mm} mm，图中材料编号所在附签不满足放置要求。")
    else:
        decision = ("ambiguous", "carrier_unknown", "无法确认编号位于外包装或固定附签。")
    return finish(decision, evidence)


def readiness():
    task = dict(rule_id="R022", rule_version="3.0", metadata=dict(package_longest_edge_mm=80))
    src = dict(material_id="probe", page_index=1)
    assert evaluate(task, [CarrierPage(source=src, number=src, carrier="attached")])["label"] == "reject"

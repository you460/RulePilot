from .f01_boundary import evidence_and_context, precondition, result

QUOTE = "使用附签承载审核字段时，至少一张图须同时显示附签、连接件和相连的商品或包装。只提交脱离载体的附签照片判为 reject。"


def evaluate(task, facts):
    condition = precondition(task,"R004","uses_tag",[])
    if condition:
        return condition
    evidence, pages = evidence_and_context(task, facts, QUOTE)
    statuses = {s.status for s,_ in pages}
    if "linked" in statuses:
        return result("pass","same_frame_connection","同一源图可定位附签、连续连接件和相连对象。",evidence)
    if statuses - {"detached","tag_only","object_only","connector_only"}:
        return result("ambiguous","connection_unconfirmed","遮挡、裁切或未能辨识载体使连接关系无法确认。",evidence)
    return result("reject","same_frame_missing","所提交图中均未同时显示附签、连接件和相连的商品或包装。",evidence)


def readiness():
    task=dict(rule_id="R004",rule_version="3.0",metadata={"scenario":{"uses_tag":False}},materials=[])
    if evaluate(task,[])["applicability"]!="not_applicable":
        raise ValueError("R004 readiness failed")

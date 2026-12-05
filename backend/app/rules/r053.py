from .f09_identity import evaluate_identity

QUOTE="包装实拍图上的主型号和材料编号须同时与证明附图中的可见字段匹配。只有图案、颜色或版式相似不满足要求。"


def evaluate(task,facts):
    return evaluate_identity("R053",QUOTE,task,facts)


def readiness():
    task=dict(rule_id="R053",rule_version="3.0",metadata={},materials=[])
    if evaluate(task,[])["label"]!="ambiguous":
        raise ValueError("R053 readiness failed")

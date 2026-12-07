from .f08_status import observations,result

QUOTE="证明文件出现清晰“作废”标记时，不论有效期是否覆盖审核日，均判为 reject。模糊到无法确认是否为作废标记时判为 ambiguous。"


def evaluate(task,facts):
    docs,ev=observations(task,facts,"R046",QUOTE)
    unknown=not docs
    for pages in docs.values():
        for page in pages:
            if page.identified and any(m.state=="void" for m in page.marks):
                return result("reject","certificate_void","证明内已定位并复读清晰作废标记。",ev)
            unknown |= not page.identified or not page.complete or any(m.state=="uncertain" for m in page.marks)
    if unknown:
        return result("ambiguous","void_state_unconfirmed","标记读数或完整可见范围不足。",ev)
    return result("pass","no_void_mark","完整检查的证明区域没有清晰或待辨认的作废标记。",ev)


def readiness():
    if evaluate(dict(rule_id="R046",rule_version="3.0",metadata={},materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R046 readiness")

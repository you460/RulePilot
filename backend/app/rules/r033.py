import re
from .f06_steps import inspect_facts,result

QUOTE="组装说明须按顺序标明“1 连接底座”“2 固定主体”“3 检查连接”。步骤缺失、重复编号或次序颠倒不符合。"
EXPECTED=[(1,"连接底座"),(2,"固定主体"),(3,"检查连接")]


def evaluate(task,facts):
    evidence,sections=inspect_facts(task,facts,"R033",QUOTE)
    passed=missing=False
    for _,page in sections:
        if page.section!="组装说明":
            continue
        steps=[]
        for row in page.lines:
            match=re.fullmatch(r"([0-9]{1,3})[.、)]?(.+)",row.text)
            if match:
                steps.append((int(match[1]),match[2]))
        numbers=[n for n,_ in steps]
        if len(set(numbers))<len(numbers) or numbers!=sorted(numbers):
            return result("reject","step_order","可见步骤编号重复或书写顺序颠倒。",evidence)
        if any(n in (1,2,3) and (n,text) not in EXPECTED and
               (page.complete or text in {action for _,action in EXPECTED}) for n,text in steps):
            return result("reject","step_content","已读出的编号与要求的动作不匹配。",evidence)
        if all(step in steps for step in EXPECTED) and not page.uncertain_steps:
            passed=True
        elif page.complete:
            missing=True
    if passed:
        return result("pass","steps_in_order","同一组装说明完整列出三项编号及动作。",evidence)
    if missing and len(sections)==1 and len(task["materials"])==1:
        return result("reject","step_missing","完整组装说明内缺少要求的编号步骤。",evidence)
    return result("ambiguous","steps_unconfirmed","可见说明不足以核实完整步骤和顺序。",evidence)


def readiness():
    if evaluate(dict(rule_id="R033",rule_version="3.0",materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R033 readiness")

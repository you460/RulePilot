from .f10_boundary import observations,result

QUOTE="材料编号可选择“包装上可见”或“固定附签上可见且连接关系明确”两种方案。任一方案完整满足即可，不得拼接两个不完整方案。"

def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R057","3.0"):
        raise ValueError("unsupported rule")
    pages=list(facts)
    seen,ev=observations(task,pages,QUOTE)
    if len({c["component_id"] for _,c in seen if isinstance(c.get("component_id"),str)})>1:
        return result("ambiguous","component_unconfirmed","图中载体对应多个组件。",ev)
    for s,_ in seen:
        if s.number=="present" and s.carrier=="package":
            return result("pass","number_on_package","同一包装上可定位材料编号。",ev)
        if s.number=="present" and s.carrier=="tag" and s.link=="attached":
            return result("pass","number_on_attached_tag","同一附签上可定位材料编号和固定连接。",ev)
    packs=[(s,c) for s,c in seen if s.carrier=="package"]
    tags=[s for s,_ in seen if s.carrier=="tag"]
    required=task["metadata"].get("required_faces")
    faces={c.get("face_id") or s.face for s,c in packs if s.number=="absent" and
           isinstance(c.get("face_id") or s.face,str) and (not s.face or c.get("face_id",s.face)==s.face)}
    scope=any(s.whole for s,_ in packs) or (isinstance(required,list) and bool(required) and
          all(isinstance(f,str) and f in faces for f in required))
    unresolved=any(not p.surfaces for m,p in zip(task["materials"],pages,strict=True)
                   if m["role"] in {"package_photos","product_photos","tag_photos"})
    if scope and not unresolved and all(s.number=="absent" for s,_ in packs) and tags and all(
            s.link=="detached" or s.number=="absent" and s.whole for s in tags):
        return result("reject","both_routes_incomplete","完整包装范围无材料编号，所示附签也均不能完整满足编号与连接要求。",ev)
    return result("ambiguous","carrier_evidence_incomplete","未确认完整方案，包装范围、附签编号或其固定关系仍有未知。",ev)

def readiness():
    if evaluate(dict(rule_id="R057",rule_version="3.0",metadata={},materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R057 probe failed")

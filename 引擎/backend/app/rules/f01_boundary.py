from app.rules.b001_facts import Source, StrictModel


class Scene(StrictModel):
    source: Source
    status: str
    basis: str
    regions: dict[str,Source]


def evidence_and_context(task, scenes, quote):
    evidence = []
    context = task["metadata"].get("material_context") or {}
    observations = []
    for material, scene in zip(task["materials"], scenes, strict=True):
        mid, page = material["material_id"], material["page_index"]
        info = context.get(mid) or {}
        observations.append((scene,info))
        for name, ref in {"材料":scene.source, **scene.regions}.items():
            if (ref.material_id,ref.page_index) != (mid,page):
                raise ValueError("scene evidence outside source page")
            evidence.append(dict(ref.model_dump(exclude_none=True),rule_quote=quote,
                                 fact=f"{name}；{scene.basis}；来源 {info.get('source_type','unknown')}。"))
    return evidence, observations


def result(label, code, reason, evidence, applicability="applicable"):
    return dict(label=label,reason_code=code,reason=reason,evidence=evidence,applicability=applicability)


def precondition(task, rule_id, key, evidence):
    if (task["rule_id"],task["rule_version"]) != (rule_id,"3.0"):
        raise ValueError("unsupported rule")
    scenario = task["metadata"].get("scenario")
    value = scenario.get(key) if isinstance(scenario,dict) else None
    if value is False:
        return result("pass","rule_not_applicable",f"任务明确声明 {key}=false。",evidence,"not_applicable")
    if value is not True:
        return result("ambiguous","condition_unknown",f"任务未明确声明 {key}。",evidence,"unknown")

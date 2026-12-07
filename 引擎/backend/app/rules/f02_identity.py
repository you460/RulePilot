"""Source-bound readings shared by three independent F02 decisions."""
from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_model


class IdentityPage(StrictModel):
    source: Source
    kind: str
    complete: bool = False
    blank: bool = False
    value: str | None = None
    item: str | None = None
    printed_page: int | None = None
    printed_total: int | None = None
    sha256: str
    pairs: list[tuple[str,str]] = []
    regions: list[Source] = []
    basis: str


def context(task, pages, rule, quote):
    if (task["rule_id"],task["rule_version"]) != (rule,"3.0"):
        raise ValueError("unsupported rule")
    evidence = []
    bound = []
    info = task["metadata"].get("material_context") or {}
    for page,material in zip(pages,task["materials"],strict=True):
        mid = material["material_id"]
        bound.append((page,material,info.get(mid) or {}))
        fact=page.basis
        if page.kind=="product":
            fact+=f" 图中实物编号 {page.item}，任务绑定 {(info.get(mid) or {}).get('component_id')}。"
        for ref in [page.source,*page.regions]:
            if (ref.material_id,ref.page_index)!=(mid,material["page_index"]):
                raise ValueError("cross-page evidence")
            evidence.append(dict(ref.model_dump(exclude_none=True),fact=fact,rule_quote=quote))
    return bound,evidence


def model(value):
    return normalize_model(value) if isinstance(value,str) else ""


def result(label, code, text, evidence, applicability="applicable"):
    return dict(label=label,reason_code=code,reason=text,evidence=evidence,applicability=applicability)


def package_values(bound):
    pages=[p for p,m,_ in bound if m["role"]=="package_photos"]
    values={model(p.value) for p in pages if p.kind=="package" and p.value}
    clear=bool(pages) and all(p.kind=="package" and p.complete for p in pages)
    return values,clear

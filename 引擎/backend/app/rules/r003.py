"""Check printed page coverage for the certificate named by the task materials."""
from app.rules.b001_facts import Source, StrictModel

QUOTE = "任务给出证明文件总页数 N 时，须提交第 1 至 N 页且每页页码可核对。明确缺页或页码超范围判为 reject；页码不可读判为 ambiguous。"


class CertificatePage(StrictModel):
    source: Source
    identified: bool
    number: int | None = None
    total: int | None = None
    raw: str | None = None
    basis: str


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R003", "3.0"):
        raise ValueError("unsupported rule")
    meta = task["metadata"]
    count = meta.get("expected_page_count")
    context = meta.get("material_context") or {}
    materials = {(m["material_id"], m["page_index"]) for m in task["materials"]
                 if m["role"] == "certificate_pages"}
    evidence = []
    pages = []
    documents = set()
    seen = set()
    for page in facts:
        key = (page.source.material_id, page.source.page_index)
        if key not in materials:
            continue
        seen.add(key)
        doc = context.get(key[0], {}).get("document_id")
        documents.add(("document", doc) if doc else ("material", key[0]))
        pages.append(page)
        evidence.append(dict(page.source.model_dump(exclude_none=True), rule_quote=QUOTE,
                             fact=f"{page.basis}；印刷读数={page.raw or '未确认'}"))
    def result(label, code, reason, applicability="applicable"):
        return dict(label=label, reason_code=code, applicability=applicability,
                    reason=reason, evidence=evidence)
    if type(count) is not int or count < 1:
        return result("ambiguous", "page_count_unknown", "缺少可信的正整数 expected_page_count。", "unknown")
    if seen != materials or len(documents) > 1:
        return result("ambiguous", "document_unconfirmed", "现有材料无法唯一绑定到待核对的同一证明。")
    known = {p.number for p in pages if p.identified and p.number is not None}
    if any(n < 1 or n > count for n in known):
        return result("reject", "page_out_of_range", f"确认的印刷页号 {sorted(known)} 超出或包含超出 1…{count} 的页号。")
    unknown = sum(not p.identified or p.number is None for p in pages)
    if len(known) + unknown < count:
        return result("reject", "page_missing", f"规定 {count} 页，已确认不同页号 {sorted(known)}，其余 {unknown} 张材料不足以补齐。")
    if unknown:
        return result("ambiguous", "page_unreadable", "存在无法核对证明标题或印刷页号的材料。")
    if any(p.total not in (None, count) for p in pages):
        return result("ambiguous", "page_total_conflict", "印刷总页数与任务给定总页数冲突，条文未给出消解方法。")
    return result("pass", "pages_complete", f"同一证明印刷页号覆盖 1…{count}，各页均可核对。")


def readiness():
    task = dict(rule_id="R003", rule_version="3.0", metadata={"expected_page_count": 1},
                materials=[dict(material_id="proof", page_index=1, role="certificate_pages")])
    for n, label in [(1, "pass"), (2, "reject"), (None, "ambiguous")]:
        page = CertificatePage(source=Source(material_id="proof", page_index=1),
                               identified=True, number=n, basis="probe")
        if evaluate(task, [page])["label"] != label:
            raise ValueError("R003 readiness failed")

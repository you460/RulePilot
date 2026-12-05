"""R048 uses task dates and the dated fields of one bound certificate."""
from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import parse_date

QUOTE = "任务提供撤回日期的证明文件，在审核基准日期早于撤回日时可继续按有效期判断；在撤回日当天及之后判为 reject。撤回日合法但早于签发日则判为 ambiguous。"
FIELDS = ("签发日","有效起始日","有效截止日")


class DateField(StrictModel):
    name: str
    source: Source
    raw: str
    value: str | None = None
    basis: str


class CertificateDates(StrictModel):
    source: Source
    identified: bool
    fields: list[DateField]


def date_value(value):
    if isinstance(value,str):
        try:
            return parse_date(value)
        except ValueError:
            pass
    return None


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"]) != ("R048","3.0"):
        raise ValueError("unsupported rule")
    metadata=task["metadata"]
    review=date_value(task.get("review_date"))
    withdrawal=date_value(metadata.get("withdrawal_date"))
    members={(m["material_id"],m["page_index"]) for m in task["materials"] if m["role"]=="certificate_pages"}
    evidence=[]
    contexts=metadata.get("material_context",{})
    docs=set()
    seen=set()
    fields={k:set() for k in FIELDS}
    for page in facts:
        src=page.source
        key=(src.material_id,src.page_index)
        if key not in members:
            continue
        if page.identified:
            seen.add(key)
        document=contexts.get(src.material_id,{}).get("document_id")
        docs.add(("document",document) if document else ("material",src.material_id))
        evidence.append(dict(src.model_dump(exclude_none=True),fact="已定位证明文件。" if page.identified else "证明文件内容未确认。",rule_quote=QUOTE))
        for field in page.fields:
            if (field.source.material_id,field.source.page_index)!=key or field.name not in fields:
                raise ValueError("unexpected certificate field")
            if page.identified:
                fields[field.name].add(date_value(field.value))
            fact=f"{field.name}的 OCR 原文“{field.raw}”。{field.basis}"
            if field.value:
                fact+=f" 图上读数 {field.value}。"
            evidence.append(dict(field.source.model_dump(exclude_none=True),fact=fact,rule_quote=QUOTE))

    def result(label,code,reason,app="applicable"):
        context=f"任务 review_date={task.get('review_date')!r}，metadata.withdrawal_date={metadata.get('withdrawal_date')!r}。"
        return dict(label=label,applicability=app,reason_code=code,reason=context+reason,evidence=evidence)
    if not withdrawal:
        return result("ambiguous","withdrawal_date_unconfirmed","撤回日缺失或不是合法公历日期。","unknown")
    if not members or seen!=members or len(docs)!=1:
        return result("ambiguous","certificate_unconfirmed","未能将相关页唯一绑定到同一证明文件。")
    def confirmed(name):
        values=fields[name]
        return next(iter(values)) if len(values)==1 else None
    issued=confirmed("签发日")
    if issued is None:
        return result("ambiguous","issue_date_unconfirmed","签发日未确认，无法排除撤回早于签发的情形。")
    if withdrawal<issued:
        return result("ambiguous","withdrawal_before_issue",f"合法撤回日早于图上签发日 {issued}，适用条文的待定情形。")
    if review is None:
        return result("ambiguous","review_date_unconfirmed","审核基准日无法确认。")
    if review>=withdrawal:
        return result("reject","withdrawn_at_review","基准日为撤回当日或之后。")
    start,end=confirmed("有效起始日"),confirmed("有效截止日")
    if start is None or end is None or start>end:
        return result("ambiguous","validity_unconfirmed","撤回前仍须核验有效期，起止日期不明或顺序矛盾。")
    inside=start<=review<=end
    return result("pass" if inside else "reject","within_validity" if inside else "outside_validity",
                  f"基准日早于撤回日，且位于含端点有效期 [{start}, {end}] "+("之内。" if inside else "之外。"))


def readiness():
    src=Source(material_id="probe",page_index=1)
    task=dict(rule_id="R048",rule_version="3.0",review_date="2030-02-01",metadata={"withdrawal_date":"2030-02-01"},
              materials=[dict(material_id="probe",page_index=1,role="certificate_pages")])
    field=DateField(name="签发日",source=src,raw="2030-01-01",value="2030-01-01",basis="probe")
    page=CertificateDates(source=src,identified=True,fields=[field])
    if evaluate(task,[page])["label"]!="reject":
        raise ValueError("R048 readiness failed")

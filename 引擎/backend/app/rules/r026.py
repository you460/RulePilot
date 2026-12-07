"""R026 interprets observed topology in a bounded mark area."""
from typing import Literal

from pydantic import Field

from app.rules.b001_facts import Source, StrictModel

QUOTE = "“三角点标”由闭合三角形边框与框内一个实心点组成。缺少任一元素、点在框外或有多个点不符合。"


class Dot(StrictModel):
    source: Source
    position: Literal["inside", "outside", "uncertain"]


class Mark(StrictModel):
    source: Source
    boundary: Source | None = None
    closed: bool | None = None
    complete: bool = False
    rings: list[Source] = Field(default_factory=list)
    dots: list[Dot]
    basis: str


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R026", "3.0"):
        raise ValueError("unsupported rule")
    members = {(m["material_id"], m["page_index"]) for m in task["materials"] if m["role"]=="package_photos"}
    evidence, results = [], []
    for mark in facts:
        src = mark.source
        if (src.material_id,src.page_index) not in members:
            continue
        def cite(ref, fact):
            if (ref.material_id,ref.page_index) != (src.material_id,src.page_index):
                raise ValueError("geometry outside source page")
            evidence.append(dict(ref.model_dump(exclude_none=True), fact=fact, rule_quote=QUOTE))
        cite(src,mark.basis)
        if mark.boundary:
            cite(mark.boundary,"三条边迹所在区域。")
        for ring in mark.rings:
            cite(ring,"可辨认的空心圆环。")
        for dot in mark.dots:
            cite(dot.source,{"inside":"实心点完全位于三角边框内。","outside":"实心点位于三角边框外。",
                             "uncertain":"实心点与边框的位置关系无法确认。"}[dot.position])
        if not mark.complete:
            results.append(("ambiguous","mark_unconfirmed","标志检查范围或边界不完整。"))
        elif mark.closed is None:
            results.append(("reject","triangle_absent","完整且有标题标识的图形区域未见三角形边框。"))
        elif not mark.closed:
            results.append(("reject","open_triangle","三条边迹之间有可见开口。"))
        elif len(mark.dots)!=1:
            results.append(("reject","dot_count","闭合三角形标志区域内可辨实心点数为 "+str(len(mark.dots))+"。"))
        elif mark.dots[0].position=="outside":
            results.append(("reject","dot_outside","实心点位于三角边框外。"))
        elif mark.dots[0].position=="inside":
            results.append(("pass","triangle_single_dot","三角边框闭合，唯一实心点完整位于框内。"))
        else:
            results.append(("ambiguous","mark_unconfirmed","点与边框的位置关系无法确认。"))
    label,code,reason=min(results,key=lambda r:("reject","ambiguous","pass").index(r[0])) if results else (
        "ambiguous","mark_unconfirmed","缺少可定位的包装标志材料。")
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    src=Source(material_id="probe",page_index=1)
    task=dict(rule_id="R026",rule_version="3.0",materials=[dict(material_id="probe",page_index=1,role="package_photos")])
    mark=Mark(source=src,closed=True,complete=True,dots=[Dot(source=src,position="inside")],basis="probe")
    if evaluate(task,[mark])["label"]!="pass":
        raise ValueError("R026 readiness failed")

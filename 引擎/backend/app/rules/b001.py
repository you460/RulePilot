"""B001 3.0/3.1 on supplied facts only; official rows are kept separate from trace."""
from dataclasses import dataclass
import json
from time import perf_counter
from pydantic import ValidationError
from app.protocol.io import loads
from app.protocol.errors import ProtocolError
from app.protocol.validation import validate_semantics
from .b001_facts import B001Facts, Metadata
from .b001_normalization import (
    normalize_text, normalize_model, normalize_material_number, valid_material_number, parse_date,
)

from .b001_requirements import APPLICABILITY, APPLICABILITY_QUOTES, THRESHOLDS

QUOTES = {
    "1": "上述两个字段应出现在同一张标签上。",
    "3": "覆盖型号可以列出多个完整型号，必须包含申报型号；不接受通配符、系列简称或外观相似替代。",
    "4": "有效起始日不得晚于有效截止日，审核基准日期应位于该有效期间内，包含起止日。",
    "5": "清楚标注“作废”的旧标签或旧文件不作为有效证据，也不能单独用于满足要求。",
}


class RuleClarificationRequired(Exception):
    """Public policy does not determine whether invalid dates establish period conflict."""


class B001InputError(ValueError):
    """Invalid task/envelope: cannot safely construct an official output row."""


@dataclass(frozen=True)
class Finding:
    clause: str
    outcome: str
    code: str
    reason: str
    records: tuple[str, ...] = ()
    sources: tuple["FactLink", ...] = ()
    context: tuple[tuple[str, str], ...] = ()
    rule_quote: str | None = None


@dataclass(frozen=True)
class FactLink:
    record_id: str
    field: str
    material_id: str
    page_index: int
    bbox: tuple[float, ...] | None
    precision: str


@dataclass(frozen=True)
class AuditReport:
    prediction: dict
    review_date: str
    findings: tuple[Finding, ...]
    uncertainties: tuple[str, ...]
    errors: tuple[str, ...]


def _page(source):
    return source.material_id, source.page_index


def _bind(task, facts):
    pages = {(m["material_id"], m["page_index"]) for m in task["materials"]}
    observed = [(m.source.material_id, m.source.page_index) for m in facts.materials]
    if len(observed) != len(set(observed)) or set(observed) != pages:
        raise ValueError("one material observation per task source page is required")
    ctx = task["metadata"].get("material_context", {})
    if not isinstance(ctx, dict):
        raise ValueError("material_context must be an object")
    for m in facts.materials:
        declared = ctx.get(m.source.material_id, {})
        if not isinstance(declared, dict):
            raise ValueError("material context entry must be an object")
        if "source_type" in declared and declared["source_type"] != m.source_type:
            raise ValueError("source_type must agree with task context")
    for record in [*facts.labels, *facts.certificates]:
        sources = list(record.sources)
        if getattr(record, "connection_source", None) is not None:
            if _page(record.connection_source) not in {_page(s) for s in record.sources}:
                raise ValueError("connection evidence must belong to this label's sources")
            sources.append(record.connection_source)
        for refs in record.field_sources.values():
            if any(_page(s) not in {_page(x) for x in record.sources} for s in refs):
                raise ValueError("field source must belong to the record pages")
            sources.extend(refs)
        for source in sources:
            if (source.material_id, source.page_index) not in pages:
                raise ValueError("evidence source is not in this task")


def _evidence(facts, findings=()):
    result = []
    for m in facts.materials:
        item = m.source.model_dump(exclude_none=True)
        item["fact"] = "Supplied material observation: " + json.dumps(
            m.model_dump(exclude={"source"}), ensure_ascii=False)
        result.append(item)
    for record in [*facts.labels, *facts.certificates]:
        for source in record.sources:
            item = source.model_dump(exclude_none=True)
            item["fact"] = "Supplied record: " + json.dumps(
                record.model_dump(exclude={"sources"}), ensure_ascii=False)
            if item not in result:  # identical references only; records are never deduplicated
                result.append(item)
    for finding in findings:
        for link in finding.sources:
            item = dict(material_id=link.material_id, page_index=link.page_index,
                        fact=finding.code + ": " + link.record_id + "." + link.field + "; " + finding.reason)
            if link.bbox is not None:
                item["bbox"] = list(link.bbox)
            if finding.rule_quote:
                item["rule_quote"] = finding.rule_quote
            if item not in result:
                result.append(item)
    return result


def _known_kind(record, kinds, observed):
    return all(observed[_page(s)].content_kind in kinds for s in record.sources)


def _check_conflicts(labels, certs, observed, add):
    # Only confirmed non-void, correctly identified records establish special conflicts.
    label_numbers = {normalize_material_number(x.material_number.value)
                     for x in labels if _known_kind(x, {"package", "tag"}, observed)
                     and all(observed[_page(s)].source_type == "photo" for s in x.sources)
                     and x.material_number.status == "value"}
    if len(label_numbers) > 1:
        add("B001.5", "conflict", "label_number_conflict",
            "同一包装的未作废标签材料编号冲突。", *(x.record_id for x in labels))
    periods = {}
    conflict_found = len(label_numbers) > 1
    unresolved = False
    for c in certs:
        if _known_kind(c, {"certificate"}, observed) and all(
                f.status == "value" for f in (c.material_number, c.start_date, c.end_date)):
            number = normalize_material_number(c.material_number.value)
            period = (normalize_text(c.start_date.value), normalize_text(c.end_date.value))
            periods.setdefault(number, []).append((period, c.record_id))
    for number, entries in periods.items():
        if len({p for p, _ in entries}) > 1:
            try:
                for period, _ in entries:
                    start, end = map(parse_date, period)
                    if start > end:
                        raise ValueError("invalid interval")
            except ValueError:
                unresolved = True
                continue
            conflict_found = True
            add("B001.5", "conflict", "certificate_period_conflict",
                "同号未作废证明的可见有效期冲突：" + number, *(r for _, r in entries))
    if unresolved and not conflict_found:
        raise RuleClarificationRequired("invalid_date_conflict_boundary_unresolved")


def _check_labels(version, meta, labels, observed, model, text, add):
    active_numbers = []
    for label in labels:
        if not _known_kind(label, {"package", "tag"}, observed):
            add("B001.1", "unknown", "label_material_unknown", "标签所属材料类型未确认。", label.record_id)
            continue
        actual = text(label, "model", "B001.1")
        number = text(label, "material_number", "B001.1")
        if actual is not None and model and normalize_model(actual) != model:
            add("B001.1", "reject", "label_model_mismatch", f"标签型号“{actual}”与申报型号“{meta.declared_model}”不一致。", label.record_id)
        if number is not None:
            active_numbers.append(normalize_material_number(number))
            if not valid_material_number(number):
                suffix = number.removeprefix("QLAB-")
                detail = f"仅有 {len(suffix)} 位数字" if (number.startswith("QLAB-") and suffix.isascii()
                                                          and suffix.isdigit() and len(suffix) < 6) else "格式不符"
                add("B001.1", "reject", "label_number_format",
                    f"标签材料编号“{number}”{detail}，要求大写 QLAB- 后接六位数字。", label.record_id)
        photographic = all(observed[_page(s)].source_type == "photo" for s in label.sources)
        if not photographic:
            unknown = any(observed[_page(s)].source_type == "unknown" for s in label.sources)
            add("B001.2", "unknown" if unknown else "reject", "label_photo_required",
                "标签证据需来自实拍材料。", label.record_id)
        if label.carrier == "outer_package":
            if not any(observed[_page(s)].content_kind == "package" for s in label.sources):
                add("B001.2", "unknown", "outer_package_source_unknown",
                    "外包装位置缺少包装图来源。", label.record_id)
            if label.printed_or_pasted is not True:
                add("B001.2", "unknown" if label.printed_or_pasted is None else "reject",
                    "outer_label_placement", "外包装标签必须印制或粘贴。", label.record_id)
        elif label.carrier == "fixed_tag":
            size = meta.package_longest_edge_mm
            if size is not None and size >= THRESHOLDS[version]:
                add("B001.2", "reject", "tag_not_allowed_at_size", f"申报包装最长边 {size:g} 毫米，达到 {version} 版的 {THRESHOLDS[version]} 毫米阈值。"
                    "图中为附签，须在外包装印制或粘贴标签。", label.record_id)
            if label.attachment == "detached":
                add("B001.2", "reject", "tag_detached", "附签未固定在包装上。", label.record_id)
            elif label.attachment == "unknown" or label.connection_visible is not True or (
                    label.connection_source is None or
                    observed[_page(label.connection_source)].content_kind != "package" or
                    observed[_page(label.connection_source)].source_type != "photo"):
                add("B001.2", "unknown", "tag_connection_unknown", "未确认同图显示附签与包装连接关系。", label.record_id)
        else:
            add("B001.2", "unknown" if label.carrier == "unknown" else "reject",
                "label_carrier", "标签载体不明或位置不符合要求。", label.record_id)

    return active_numbers


def _check_certificates(certs, observed, model, active_numbers, review, text, add):
    for cert in certs:
        if not _known_kind(cert, {"certificate"}, observed):
            add("B001.3", "unknown", "certificate_material_unknown", "证明材料类型未确认。", cert.record_id)
            continue
        number = text(cert, "material_number", "B001.3")
        if number is not None:
            if not valid_material_number(number):
                add("B001.3", "reject", "certificate_number_format", "证明编号格式不符合要求。", cert.record_id)
            if active_numbers and any(normalize_material_number(number) != n for n in active_numbers):
                add("B001.3", "reject", "cross_material_number_mismatch", f"证明材料编号“{number}”与标签材料编号“"
                    + "、".join(dict.fromkeys(n for n in active_numbers if normalize_material_number(number) != n))
                    + "”不一致。", cert.record_id)
        if cert.covered_models_status == "value":
            if model and model not in {normalize_model(x) for x in cert.covered_models}:
                add("B001.3", "reject", "model_not_covered", "证明未精确覆盖申报型号。", cert.record_id)
        else:
            absent = cert.covered_models_status == "absent" and cert.scope_complete
            add("B001.3", "reject" if absent else "unknown", "coverage_" + cert.covered_models_status,
                "覆盖型号缺失或不可确认。", cert.record_id)
        dates = []
        for field in ("start_date", "end_date"):
            raw = text(cert, field, "B001.4")
            try:
                dates.append(parse_date(raw) if raw is not None else None)
            except ValueError:
                dates.append(None)
                add("B001.4", "reject", "invalid_calendar_date", f"证明的{'有效起始日' if field == 'start_date' else '有效截止日'}“{raw}”不是合法公历日期。", cert.record_id)
        start, end = dates
        if start is not None and end is not None and not start <= review <= end:
            add("B001.4", "reject", "outside_validity", f"证明有效期为 {start} 至 {end}，审核基准日为 {review}，"
                + ("有效起始日晚于截止日。" if start > end else "审核基准日在闭区间之外。"), cert.record_id)


def _finding(task, facts, clause, outcome, code, reason, records):
    by_id = {r.record_id: r for r in [*facts.labels, *facts.certificates]}
    ids = list(records)
    if code == "cross_material_number_mismatch":
        ids += [r.record_id for r in facts.labels if r.voided == "no"
                and r.material_number.status == "value"
                and _known_kind(r, {"package", "tag"}, {_page(m.source): m for m in facts.materials})]
    if code == "requirements_satisfied":
        ids = [r.record_id for r in [*facts.labels, *facts.certificates] if r.voided == "no"]
    fields = {
        "label_model_mismatch": ("model",),
        "label_model_occluded": ("model",),
        "model_not_covered": ("covered_models",),
        "tag_detached": ("attachment", "connection_visible", "connection_source"),
        "cross_material_number_mismatch": ("material_number",),
        "outside_validity": ("start_date", "end_date"),
        "invalid_calendar_date": ("start_date", "end_date"),
        "tag_connection_unknown": ("attachment", "connection_visible"),
        "label_number_conflict": ("material_number",),
        "certificate_period_conflict": ("material_number", "start_date", "end_date"),
    }.get(code)
    links = []
    for rid in dict.fromkeys(ids):
        r = by_id[rid]
        selected = fields or tuple(type(r).model_fields.keys() - {"sources", "field_sources", "record_id", "model_occluded"})
        for field in sorted(selected):
            if not hasattr(r, field):
                continue
            if field == "connection_source":
                if r.connection_source is None:
                    continue  # Never borrow the record region for a missing source.
                refs = [r.connection_source]
                precision = "field" if r.connection_source.bbox is not None else "record"
            elif field == "connection_visible" and getattr(r, "connection_source", None):
                refs = [r.connection_source]
                precision = "field" if r.connection_source.bbox is not None else "record"
            else:
                refs = r.field_sources.get(field, r.sources)
                precision = "field" if field in r.field_sources else "record"
            for src in refs:
                link = FactLink(rid, field, src.material_id, src.page_index,
                                tuple(src.bbox) if src.bbox is not None else None, precision)
                if link not in links:
                    links.append(link)
    context_names = {
        "label_model_mismatch": ("metadata.declared_model",),
        "label_model_occluded": ("metadata.declared_model",),
        "model_not_covered": ("metadata.declared_model",),
        "outside_validity": ("review_date",),
        "invalid_calendar_date": ("review_date",),
        "tag_not_allowed_at_size": ("metadata.package_longest_edge_mm", "rule_version"),
        "package_size_unknown": ("metadata.package_longest_edge_mm",),
        "declared_model_unknown": ("metadata.declared_model",),
        "rule_not_applicable": ("metadata.market", "metadata.category", "metadata.power_mode"),
        "applicability_unknown": ("metadata.market", "metadata.category", "metadata.power_mode"),
    }.get(code, ())
    context = tuple((name, json.dumps(task["metadata"].get(name.split(".")[1])
                     if name.startswith("metadata.") else task.get(name), ensure_ascii=False))
                    for name in context_names)
    if code == "invalid_calendar_date":
        # Keep task review_date separate from each certificate observation.
        context += tuple((f"facts.certificates.{rid}.{field}",
                          json.dumps(getattr(by_id[rid], field).model_dump(), ensure_ascii=False))
                         for rid in dict.fromkeys(ids) for field in ("start_date", "end_date"))
    if not ids:
        # Absence/inspection judgments cite supplied collection context, not invented image regions.
        context += (("facts.materials", json.dumps(
            [m.model_dump() for m in facts.materials], ensure_ascii=False)),)
        if code == "active_label_required":
            context += (("facts.labels", json.dumps([r.record_id for r in facts.labels])),)
        if code == "active_certificate_required":
            context += (("facts.certificates", json.dumps([r.record_id for r in facts.certificates])),)
    # Literal excerpts checked against public B001 text; no invented quotation for general findings.
    quote = {
        "B001.1": "包装上应清晰展示一个“型号”字段和一个“材料编号”字段。",
        "B001.2": "上述两个字段应出现在同一张标签上。",
        "B001.3": "材料编号应与包装或符合第 2 项要求的附签上的编号一致。",
        "B001.4": QUOTES["4"],
        "B001.5": QUOTES["5"],
    }.get(clause, APPLICABILITY_QUOTES.get(code))
    if code == "package_photo_required":
        quote = "应按以下要求提交包装实拍图和一份关联证明文件。"
    if code in ("outer_label_placement", "outer_package_source_unknown", "label_carrier"):
        quote = "标签应印制或粘贴在外包装上。"
    if code.startswith("material_number_"):
        quote = "包装上应清晰展示一个“型号”字段和一个“材料编号”字段。" if clause == "B001.1" else "证明文件应具有“材料编号”“覆盖型号”“有效起始日”“有效截止日”四个字段。"
    if code == "active_certificate_required" or code == "certificate_material_unknown":
        quote = "证明文件应具有“材料编号”“覆盖型号”“有效起始日”“有效截止日”四个字段。"
    if code == "invalid_calendar_date":
        quote = "缺失日期、非法日期或已经明确超出有效期间，均属于不符合要求；"
    if code == "label_model_mismatch":
        quote = "型号经总则规定的型号归一化后，应与商品申报型号一致。"
    if code in ("tag_connection_unknown", "tag_detached"):
        quote = "实拍图必须同时显示附签与该包装的连接关系。"
    if code in ("label_number_format", "certificate_number_format"):
        quote = "材料编号应采用 QLAB- 后接 6 位十进制数字的形式，前缀必须大写；不得缺位、多位或使用相似字母代替数字。"
    if code == "model_not_covered" or code.startswith("coverage_"):
        quote = QUOTES["3"]
    if code == "label_number_conflict":
        quote = "同一包装的多份未作废标签存在不同的“材料编号”值"
    if code == "certificate_period_conflict":
        quote = "两份未标注作废的同号证明文件有效期不同"
    if code == "tag_not_allowed_at_size":
        quote = "包装最长边不小于 " + str(THRESHOLDS[task["rule_version"]]) + " 毫米时，标签应印制或粘贴在外包装上。"
    return Finding(clause, outcome, code, reason, tuple(dict.fromkeys(ids)), tuple(links), context, quote)


def _decide(task, meta, facts, review):
    findings = []

    def add(clause, outcome, code, reason, *records):
        findings.append(_finding(task, facts, clause, outcome, code, reason, records))

    conditions = [(name, getattr(meta, name), expected) for name, expected in APPLICABILITY]
    names = {"market": "市场", "category": "类别", "power_mode": "供电方式"}
    exclusions = [f"申报{names[name]}为“{value}”，规则要求“{expected}”" for name, value, expected in conditions
                  if value is not None and normalize_text(value) and normalize_text(value) != expected]
    if exclusions:
        add("总则.1", "pass", "rule_not_applicable", "；".join(exclusions) + "，本规则不适用。")
        return "pass", "not_applicable", findings
    missing = [name for name, value, _ in conditions
               if value is None or not normalize_text(value)]
    if missing:
        add("总则.1", "unknown", "applicability_unknown", "适用条件未知：" + ", ".join(missing))
        return "ambiguous", "unknown", findings

    observed = {_page(m.source): m for m in facts.materials}
    if any(m.access == "error" for m in facts.materials):
        raise OSError("material access failed")
    labels = [x for x in facts.labels if x.voided == "no"]
    certs = [x for x in facts.certificates if x.voided == "no"]

    _check_conflicts(labels, certs, observed, add)
    if findings:
        return "ambiguous", "applicable", findings

    for label in facts.labels:
        if (label.voided != "yes" and label.model_occluded and _known_kind(label, {"package"}, observed)
                and all(observed[_page(s)].source_type == "photo" for s in label.sources)):
            add("B001.1", "unknown", "label_model_occluded",
                "包装标签的型号行可定位，但型号值被遮挡，无法读清。不能用申报型号或证明上的型号补全，需人工核验。", label.record_id)
    complete = all(m.inspection == "complete" and m.content_kind != "unknown"
                   for m in facts.materials if m.content_kind != "other")
    for r in [*facts.labels, *facts.certificates]:
        if r.voided == "unknown":
            add("B001.5", "unknown", "void_state_unknown", "作废状态无法确认。", r.record_id)
    if not complete:
        add("总则.2", "unknown", "inspection_incomplete", "材料检查范围不完整或材料类型未知。")
    if not any(m.content_kind == "package" and m.source_type == "photo" for m in facts.materials):
        uncertain = any(m.content_kind in {"unknown", "package"} and m.source_type in {"unknown", "photo"}
                        for m in facts.materials)
        # A known non-photo cannot satisfy the source requirement. Keep the existing
        # uncertainty if unclassified material can conceal a higher-priority duplicate-record conflict.
        newly_excluded = any(m.content_kind == "unknown" and m.source_type in {"design", "render"} for m in facts.materials)
        if newly_excluded and not uncertain:
            possible_labels = sum(m.content_kind in {"package", "tag", "unknown"} for m in facts.materials)
            known_certificates = sum(m.content_kind == "certificate" for m in facts.materials)
            uncertain = (possible_labels > 1 or known_certificates > 1
                         or any(m.repeated_record_fields for m in facts.materials))
        add("B001.2", "unknown" if uncertain else "reject", "package_photo_required",
            "不能确认包装实拍证据。" if uncertain else "未提交符合要求的包装实拍证据。")
    if not labels:
        uncertain = not complete or any(x.voided == "unknown" for x in facts.labels)
        add("B001.1", "unknown" if uncertain else "reject", "active_label_required",
            "没有可用于满足要求的已确认未作废标签。")
    if not certs:
        only_package = (len(facts.materials) == 1 and facts.materials[0].content_kind == "package"
                        and facts.materials[0].single_package_only and not facts.certificates)
        uncertain = (not complete or any(x.voided == "unknown" for x in facts.certificates)) and not only_package
        add("B001.3", "unknown" if uncertain else "reject", "active_certificate_required",
            "没有可用于满足要求的已确认未作废证明。")
    model = normalize_model(meta.declared_model) if meta.declared_model else ""
    if not model:
        add("B001.1", "unknown", "declared_model_unknown", "申报型号未知。")
    if meta.package_longest_edge_mm is None:
        add("B001.2", "unknown", "package_size_unknown", "申报包装最长边未知；不从图片推算。")

    def text(record, field, clause):
        value = getattr(record, field)
        if value.status == "value":
            return normalize_text(value.value)
        confirmed_absent = value.status == "absent" and record.scope_complete
        add(clause, "reject" if confirmed_absent else "unknown", field + "_" + value.status,
            {"model": "包装标签的型号", "material_number": "材料编号",
             "start_date": "有效起始日", "end_date": "有效截止日"}[field]
            + ("在完整清晰的记录范围内确认缺失。" if confirmed_absent else "缺少可确认的图上证据。"),
            record.record_id)
        return None

    active_numbers = _check_labels(task["rule_version"], meta, labels, observed, model, text, add)
    _check_certificates(certs, observed, model, active_numbers, review, text, add)
    if any(f.outcome == "reject" for f in findings):
        return "reject", "applicable", findings
    if any(f.outcome == "unknown" for f in findings):
        return "ambiguous", "applicable", findings
    version = task["rule_version"]
    reasons = [f"标签型号与申报型号“{meta.declared_model}”一致，关联证明覆盖该型号，"
               f"标签与证明材料编号一致（{active_numbers[0]}）。"]
    if any(label.carrier == "fixed_tag" for label in labels):
        reasons.append(f"申报包装最长边 {meta.package_longest_edge_mm:g} 毫米，小于 {version} 版的 "
                       f"{THRESHOLDS[version]} 毫米阈值，实拍图显示附签已固定在包装上。")
    elif all(label.carrier == "outer_package" for label in labels):
        reasons.append("标签印制或粘贴在外包装上。")
    periods = dict.fromkeys((parse_date(cert.start_date.value), parse_date(cert.end_date.value)) for cert in certs)
    for start, end in periods:
        position = "等于有效截止日" if review == end else "等于有效起始日" if review == start else "位于有效期内"
        reasons.append(f"证明有效期为 {start} 至 {end}，审核基准日 {review} {position}，起止日均有效。")
    add("B001.1-6", "pass", "requirements_satisfied", "".join(reasons))
    return "pass", "applicable", findings


def evaluate_b001(task: dict, facts: dict | bytes | str, *, artifact_version: str,
                  trace_id: str) -> AuditReport:
    """No I/O. Invalid official task raises; valid task + bad facts yields error, never ambiguous."""
    started = perf_counter()
    try:
        validate_semantics("input", task)
    except ProtocolError as exc:
        raise B001InputError("invalid official task") from exc
    if any(type(v) is not str or not v.strip() or len(v) > 256 for v in (artifact_version, trace_id)):
        raise B001InputError("artifact_version and trace_id must be explicit nonblank identifiers")
    prediction = {k: task[k] for k in ("audit_unit_id", "rule_id", "rule_version")}
    prediction.update(artifact_version=artifact_version, trace_id=trace_id, cost_units=None)
    findings, errors, evidence = [], [], []
    try:
        if task["rule_id"] != "B001" or task["rule_version"] not in THRESHOLDS:
            raise ValueError("unsupported explicit rule/version")
        review = parse_date(task["review_date"])
        meta = Metadata.model_validate(task["metadata"])
        supplied = loads(facts) if isinstance(facts, (bytes, str)) else facts
        checked = B001Facts.model_validate(supplied)
        _bind(task, checked)
        label, applicability, findings = _decide(task, meta, checked, review)
        evidence = _evidence(checked, findings) if applicability == "applicable" else []
        prediction.update(execution_status="completed", label=label, applicability=applicability,
                          reason_code=findings[0].code if label == "pass" else
                          next(f.code for f in findings if f.outcome in
                               (("conflict", "unknown") if label == "ambiguous" else ("reject",))),
                          reason="; ".join(f.clause + ": " + f.reason for f in findings
                                           if label != "reject" or f.outcome == "reject"))
    except RuleClarificationRequired:
        errors = ["rule_clarification_required"]
    except (ValidationError, ValueError, ProtocolError):
        errors = ["input_validation_error"]
    except OSError:
        errors = ["material_access_error"]
    except Exception:
        errors = ["rule_execution_error"]
    if errors:
        prediction.update(execution_status="error", label=None, applicability=None,
                          reason_code="execution_error", reason="B001 execution failed: " + errors[0],
                          error_code=errors[0])
        evidence = []
    prediction.update(evidence=evidence, latency_ms=(perf_counter() - started) * 1000)
    try:
        validate_semantics("output", prediction, task=task, expected_artifact_version=artifact_version)
    except ProtocolError:
        errors = ["output_contract_error"]
        prediction.update(execution_status="error", label=None, applicability=None, evidence=[],
                          reason_code="execution_error", reason="B001 output contract validation failed.",
                          error_code=errors[0])
        validate_semantics("output", prediction, task=task, expected_artifact_version=artifact_version)
    return AuditReport(prediction, task["review_date"], tuple(findings),
                       tuple(f.reason for f in findings if f.outcome in ("unknown", "conflict")),
                       tuple(errors))

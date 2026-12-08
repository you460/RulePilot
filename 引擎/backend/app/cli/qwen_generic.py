"""Universal VLM fallback consumer for the 51 advanced rules without dedicated parsers.

Local deterministic OCR/geometry always runs first so verified local decisions are
never overridden. Only when local evaluation returns ``ambiguous`` AND verified
VLM cache/spool responses exist for the task's materials does this module attempt:
  1. Tier A: convert structured VLM fields/warnings into the rule's native Pydantic
     fact model and re-run the deterministic rule evaluator.
  2. Tier B: grounded generic VLM verdict fusion with strict occlusion protection,
     non-empty evidence grounding, and full protocol output validation.
"""
import hashlib
import importlib
import json
from pathlib import Path

from app.protocol.validation import validate_semantics
from app.rules.b001_facts import Source
from app.rules.b001_normalization import normalize_model, normalize_text
from .qwen_gateway import cache_name, prompt_for
from .runtime import read_bytes

DEDICATED_VISION_RULES = frozenset({
    "B001", "R003", "R007", "R014", "R031",
    "R039", "R045", "R047", "R049", "R055",
})

_OCCLUSION_MARKERS = (
    "unreadable", "obscured", "opaque_patch", "masked",
    "遮挡", "涂抹", "覆盖", "无法辨认",
)


def rule_quote(rule_id: str) -> str:
    """Return the official rule quote text for a rule ID."""
    try:
        mod = importlib.import_module(f"app.rules.{rule_id.lower()}")
        q = getattr(mod, "QUOTE", None)
        if isinstance(q, str) and q.strip():
            return q.strip()
    except Exception:
        pass
    try:
        from app.rules.advanced_f02 import QUOTES
        if rule_id in QUOTES:
            return QUOTES[rule_id]
    except Exception:
        pass
    return f"{rule_id} 审核规则要求"


def _norm_box(box):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    if not all(type(n) in (int, float) and 0 <= n <= 1000 for n in box):
        return None
    if not (box[0] < box[2] and box[1] < box[3]):
        return None
    return [round(n / 1000.0, 6) for n in box]


def _local_occluded(facts, observations) -> bool:
    for fact in facts:
        dumped = json.dumps(
            fact.model_dump(exclude_none=True) if hasattr(fact, "model_dump") else str(fact),
            ensure_ascii=False,
        ).lower()
        if any(m in dumped for m in _OCCLUSION_MARKERS):
            return True
    for obs in observations:
        for key in ("reason", "failure", "status", "local_fallback"):
            val = str(obs.get(key) or "").lower()
            if any(m in val for m in _OCCLUSION_MARKERS):
                return True
    return False


def _load_vision_answer(raw_sha: str, rule_id: str, material: dict, log: dict, job: dict):
    model = job.get("vision_model")
    if not model or not raw_sha:
        return None
    filename = cache_name(model, prompt_for(rule_id), raw_sha)
    record = None
    mode = None
    for candidate_mode, root in (
        ("loopback" if job.get("qwen_local_port") else "live", job.get("qwen_spool")),
        ("replay", job.get("qwen_cache")),
    ):
        if root and (Path(root) / filename).is_file():
            try:
                record = json.loads(read_bytes(Path(root) / filename))
                mode = candidate_mode
                break
            except Exception:
                return None
    if not isinstance(record, dict):
        return None
    if record.get("image_sha256") != raw_sha or record.get("model") != model:
        return None
    if "error" in record:
        log["gateway_failure"] = record["error"]
        return None
    response = record.get("response") or {}
    choices = response.get("choices") or []
    if not choices or choices[0].get("finish_reason") != "stop":
        return None
    try:
        answer = json.loads(choices[0]["message"]["content"])
    except Exception:
        return None
    if isinstance(answer, list) and len(answer) == 1 and isinstance(answer[0], dict):
        answer = answer[0]
    if not isinstance(answer, dict):
        return None
    log["vision"] = dict(
        model=model,
        mode=mode,
        cache_key=filename[:-5],
        request_id=response.get("id"),
        usage=response.get("usage"),
        answer=answer,
    )
    return answer


def _try_structured_reeval(task, materials, answers, artifact_version, trace_id):
    """Tier A: map structured VLM fields/warnings into native rule fact models."""
    from .r007 import prediction

    rule_id = task["rule_id"]
    vlm_facts = None

    if rule_id in {"R008", "R009", "R010", "R011", "R012"}:
        from app.rules.advanced_f02 import Observation
        obs_list = []
        for mat, ans in zip(materials, answers):
            carrier = ans.get("carrier")
            complete = ans.get("complete") is True
            occluded = ans.get("occluded") is True
            fields = ans.get("fields") or []
            models = []
            box = None
            for f in fields:
                if not isinstance(f, dict):
                    continue
                val = f.get("value")
                if isinstance(val, str) and normalize_model(val):
                    models.append(val.strip())
                    if box is None:
                        box = _norm_box(f.get("box"))
            src = Source(material_id=mat["material_id"], page_index=mat["page_index"], bbox=box)
            vis = "unreadable" if occluded else ("complete" if complete and carrier == "outer_package" else "unknown")
            target = "套装外包装组件型号列表" if rule_id == "R008" else "包装型号"
            obs_list.append(Observation(source=src, target=target, visibility=vis, models=models))
        vlm_facts = obs_list

    elif rule_id == "R043":
        from app.rules.f08_fields import Entry, FieldsPage
        pages = []
        for mat, ans in zip(materials, answers):
            carrier = ans.get("carrier")
            cert = carrier in {"certificate_first_page", "certificate_page"}
            first = (carrier == "certificate_first_page") if cert else None
            complete = ans.get("complete") is True and ans.get("occluded") is not True
            entries = []
            for f in ans.get("fields") or []:
                if not isinstance(f, dict):
                    continue
                name, val = f.get("name"), f.get("value")
                if isinstance(name, str) and name.strip() and isinstance(val, str) and normalize_text(val):
                    src = Source(material_id=mat["material_id"], page_index=mat["page_index"], bbox=_norm_box(f.get("box")))
                    entries.append(Entry(source=src, name=name.strip(), value=val.strip()))
            src = Source(material_id=mat["material_id"], page_index=mat["page_index"])
            pages.append(FieldsPage(
                source=src, identified=cert, first=first, pagination=None,
                complete=complete, entries=entries,
                basis="VLM 复核提取到证明文件字段。" if entries else "VLM 复核未见对应字段。",
            ))
        vlm_facts = pages

    elif rule_id in {"R032", "R036"}:
        from app.rules.f06_warn import Reading, WarningPage, WarningPanel
        pages = []
        for mat, ans in zip(materials, answers):
            carrier = ans.get("carrier")
            complete = ans.get("complete") is True and ans.get("occluded") is not True
            readings = []
            for w in ans.get("warnings") or []:
                if isinstance(w, str) and w.strip():
                    src = Source(material_id=mat["material_id"], page_index=mat["page_index"], bbox=[0.0, 0.0, 1.0, 1.0])
                    readings.append(Reading(source=src, text=w.strip()))
            for f in ans.get("fields") or []:
                if isinstance(f, dict) and isinstance(f.get("value"), str) and f["value"].strip():
                    src = Source(material_id=mat["material_id"], page_index=mat["page_index"], bbox=_norm_box(f.get("box")) or [0.0, 0.0, 1.0, 1.0])
                    readings.append(Reading(source=src, text=f["value"].strip()))
            src = Source(material_id=mat["material_id"], page_index=mat["page_index"])
            panel = WarningPanel(source=src, complete=complete, readings=readings) if readings or complete else None
            pages.append(WarningPage(
                source=src,
                package=carrier == "outer_package",
                complete=complete,
                panels=[panel] if panel else [],
                basis="VLM 复核提取到警示语信息。" if readings else "VLM 复核未见警示语。",
            ))
        vlm_facts = pages

    if not vlm_facts:
        return None

    try:
        candidate = prediction(task, vlm_facts, artifact_version, trace_id)
        if candidate.get("label") in ("pass", "reject"):
            probe = dict(candidate, latency_ms=0.0)
            validate_semantics("output", probe, task=task, expected_artifact_version=artifact_version)
            return candidate, vlm_facts, "structured_fact_reeval"
    except Exception:
        return None
    return None


def corroborate_generic(task, facts, local_row, observations, job, artifact_version, trace_id):
    """Attempt VLM corroboration when local deterministic evaluation returned ambiguous."""
    rule_id = task["rule_id"]
    if rule_id in DEDICATED_VISION_RULES:
        return None
    if local_row.get("label") != "ambiguous":
        return None
    if _local_occluded(facts, observations):
        return None

    materials = task.get("materials") or []
    if not materials or len(observations) != len(materials):
        return None

    answers = []
    for mat, log in zip(materials, observations):
        raw_sha = log.get("pdf_rendered_sha256") or log.get("sha256")
        ans = _load_vision_answer(raw_sha, rule_id, mat, log, job)
        if ans is None:
            return None
        # Hard occlusion guard: if VLM reports occlusion on any material, keep ambiguous.
        if ans.get("occluded") is True:
            return None
        answers.append(ans)

    # Tier A: native deterministic rule re-evaluation from structured VLM extractions.
    try:
        tier_a = _try_structured_reeval(task, materials, answers, artifact_version, trace_id)
    except Exception:
        tier_a = None
    if tier_a is not None:
        return tier_a

    # Tier B: grounded generic VLM verdict fusion.
    if not any(ans.get("complete") is True for ans in answers):
        return None
    if any(ans.get("occluded") is not False for ans in answers):
        return None

    hints = {
        ans.get("verdict_hint")
        for ans in answers
        if ans.get("verdict_hint") in ("pass", "reject")
    }
    if len(hints) != 1:
        return None
    verdict = next(iter(hints))

    quote = rule_quote(rule_id)
    evidence = []
    reasons = []
    for mat, ans in zip(materials, answers):
        r = ans.get("reason")
        if isinstance(r, str) and r.strip():
            reasons.append(r.strip())
        for f in ans.get("fields") or []:
            if not isinstance(f, dict):
                continue
            name, val = f.get("name"), f.get("value")
            if isinstance(val, str) and val.strip():
                item = dict(
                    material_id=mat["material_id"],
                    page_index=mat["page_index"],
                    rule_quote=quote,
                    fact=f"{name.strip()}：{val.strip()}" if isinstance(name, str) and name.strip() else val.strip(),
                )
                box = _norm_box(f.get("box"))
                if box is not None:
                    item["bbox"] = box
                evidence.append(item)
        for w in ans.get("warnings") or []:
            if isinstance(w, str) and w.strip():
                evidence.append(dict(
                    material_id=mat["material_id"],
                    page_index=mat["page_index"],
                    rule_quote=quote,
                    fact=f"警示/标记：{w.strip()}",
                ))
        for sym in ans.get("symbols") or []:
            if isinstance(sym, str) and sym.strip():
                evidence.append(dict(
                    material_id=mat["material_id"],
                    page_index=mat["page_index"],
                    rule_quote=quote,
                    fact=f"图形/状态：{sym.strip()}",
                ))

    if not evidence or not reasons:
        return None

    candidate = {
        "audit_unit_id": task["audit_unit_id"],
        "rule_id": rule_id,
        "rule_version": task["rule_version"],
        "execution_status": "completed",
        "label": verdict,
        "applicability": "applicable",
        "evidence": evidence[:6],
        "reason_code": "vision_corroborated_pass" if verdict == "pass" else "vision_corroborated_reject",
        "reason": "；".join(dict.fromkeys(reasons))[:240],
        "artifact_version": artifact_version,
        "trace_id": trace_id,
        "cost_units": None,
    }
    try:
        probe = dict(candidate, latency_ms=0.0)
        validate_semantics("output", probe, task=task, expected_artifact_version=artifact_version)
    except Exception:
        return None
    return candidate, None, "generic_vision_corroborated"

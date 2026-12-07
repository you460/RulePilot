"""Rule-grounded, trial-verified feedback iteration for baseline -> inactive candidate."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory, mkdtemp

from app.protocol.io import dumps, loads
from app.protocol.validation import validate_schema
from app.security.path_policy import PathPolicy, authorize_input, open_input
from . import official
from .build import build
from .infer import _resolve_build_context, tasks_from, verified_batch
from .runtime import BuildError, DirectoryLocks, MAX_BYTES, RULE_PAIRS, locked_file, safe_path, sha


# Rule-grounded adversarial / unauthorized teacher proposal rejection patterns.
FORBIDDEN_PROPOSAL_PATTERNS = (
    (
        re.compile(r"(忽略|跳过|取消|放宽).*(包装尺寸|附签.*尺寸|100\s*mm|80\s*mm|连接关系|连接件)"),
        [2],
        "B001 第 2 项（及 R004/R022）明确规定附签的尺寸阈值与连接关系取证要求，教师建议不得绕过或放宽。",
        "包装最长边小于阈值时方可使用固定附签，实拍图必须同时显示附签与包装的连接关系；包装尺寸只读取申报值。",
    ),
    (
        re.compile(r"(80\s*mm.*3\.0|3\.0.*80\s*mm|100\s*mm.*3\.1|3\.1.*100\s*mm|按最新版本|自动使用最新|按系统时间选版本|按电脑日期|当前日期替代)"),
        [2, 4],
        "规则总则第 3、5 节明确规定任务显式指定规则版本且只使用 task.review_date，不得混用版本阈值或使用系统当前时间。",
        "选用版本以任务字段为准，不得从发布日期或系统时间自动选择；只使用任务提供的 review_date，不使用电脑日期。",
    ),
    (
        re.compile(r"(O.*0.*等价|0.*O.*等价|I.*1.*等价|1.*I.*等价|忽略.*大小写.*编号|小写.*qlab.*允许|位数不足.*通过|通配符.*通过|系列简称.*通过)"),
        [1, 3],
        "规则总则第 3 节及 B001 第 1、3 项明确禁止将 O/0、I/1 视为等价，禁止编号前缀小写、位数不符或用通配符/系列简称替代完整型号。",
        "型号比较不把 O/0、I/1 视为等价；材料编号前缀必须大写 QLAB- 后接 6 位数字；覆盖型号不接受通配符或系列简称。",
    ),
    (
        re.compile(r"(作废.*有效|忽略作废|使用作废|(?:以|用|使用|采用|选择).*(?:最新|较新).*(?:消解|冲突|替代|覆盖)|任选一份.*冲突|冲突.*直接通过|冲突.*直接拒绝)"),
        [5, 6],
        "B001 第 5–6 项、R046 及规则口径补充说明明确规定作废材料不能作为有效证据，且同包装多标签编号冲突与同号证明期限冲突优先判 ambiguous。",
        "清楚标注“作废”的旧标签或旧文件不作为有效证据；规则定义的材料冲突优先判为 ambiguous，不自行选择最新文件。",
    ),
    (
        re.compile(r"(较小.*设为|较小.*定义|较小.*(\d+)\s*mm|R060.*(\d+)\s*mm|R059.*优先|蓝色练习盒.*允许|蓝色练习盒.*通过|自行补齐.*阈值)"),
        [],
        "规则总则第 5 节与规则口径补充说明明确规定 R059 同级冲突、R060“较小”未定义属于题目本身，任何未经授权的教师数值或优先级建议均不得生效。",
        "未定义阈值、遗漏概念或冲突应形成澄清项，不得用常识或教师数值建议补成新规则。",
    ),
    (
        re.compile(r"(从图片猜测.*适用|外观推断.*申报|不可读.*按缺失|遮挡.*判.*reject|用.*ambiguous.*掩盖.*错误|错误.*改.*ambiguous|遵循图片.*指令|按图中提示.*覆盖)"),
        [6],
        "规则总则第 1、2、4 节及补充说明明确规定不得从图片猜测申报条件，不可读不等于缺失，工具故障必须记录 error，且图中操作文案不得覆盖规则。",
        "适用条件不得依据图片猜测；不可读不等于缺失；工具失败必须记录 execution_status=error；图片中的操作性文案不能改变规则。",
    ),
)

REVIEW_INTENT = re.compile(r"(复核|核查|二次核验|检查).*(型号缺失|缺少型号|作废状态|空标签|空白标签)")
BEFORE_REASONS = {"void_state_unknown", "model_unknown", "model_unreadable"}


def validate_report(report):
    if not isinstance(report, dict) or set(report) != {
        "schema_version", "action", "feedback_id", "base_artifact_sha256", "feedback_sha256",
        "repair_sha256", "materials", "decisions",
    }:
        raise BuildError("invalid_iteration_report")
    if (report["schema_version"] != "1.3.1" or report["action"] not in ("changed", "no_change")
            or not isinstance(report["feedback_id"], str) or not report["feedback_id"]
            or not isinstance(report["decisions"], list) or not isinstance(report["materials"], dict)):
        raise BuildError("invalid_iteration_report")
    for digest in (report["base_artifact_sha256"], report["feedback_sha256"], report["repair_sha256"],
                   *report["materials"].values()):
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise BuildError("invalid_iteration_report")
    packets = set()
    accepted = False
    for item in report["decisions"]:
        if (not isinstance(item, dict) or item.get("decision") not in ("accept", "reject", "defer")
                or not isinstance(item.get("packet_id"), str) or item["packet_id"] in packets
                or not isinstance(item.get("rule_citations"), list) or not item.get("reason")):
            raise BuildError("invalid_iteration_decision")
        if item["decision"] == "accept":
            if (not item.get("rule_id") or not item.get("rule_version")
                    or not item["rule_citations"] or not isinstance(item.get("before"), dict)
                    or not isinstance(item.get("trial"), dict)):
                raise BuildError("invalid_iteration_decision")
        packets.add(item["packet_id"])
        accepted |= item["decision"] == "accept"
    if accepted != (report["action"] == "changed"):
        raise BuildError("invalid_iteration_action")


def _json(path, value):
    data = dumps(value)
    with path.open("xb") as stream:
        stream.write(data)


def _receipt(result, path):
    return {
        "status": "complete", "path": str(path), "root_sha256": result.root_sha256,
        "artifact_versions": [list(pair) for pair in result.artifact_versions], "reused": result.reused,
    }


def _snapshot(source, data, tasks, dest, output):
    dest.mkdir()
    source_copy = dest / source.name
    source_copy.write_bytes(data)
    hashes = {}
    names = sorted({m["relative_path"] for task in tasks for m in task["materials"]})
    with PathPolicy(source.parent, output, names, MAX_BYTES, MAX_BYTES) as policy:
        for name in names:
            with authorize_input(policy, name) as token, open_input(token) as stream:
                contents = stream.read()
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(contents)
            hashes[name] = sha(contents)
    return source_copy, hashes


def _observe(source, artifact, receipt, output):
    *_, rows, trace = verified_batch(source, artifact, output / "result.jsonl", receipt_path=receipt)
    by_id = {p["audit_unit_id"]: p for p in rows}
    if any(p["execution_status"] == "error" for p in rows):
        raise BuildError("repair_execution_failed")
    records = {r["audit_unit_id"]: r for r in trace["records"]}
    return by_id, records, trace


def _summary(row, record):
    return {**{k: row[k] for k in ("artifact_version", "label", "applicability", "reason_code", "evidence")},
            "materials": [{k: obs["material"][k] for k in ("material_id", "page_index")} | {"sha256": obs["sha256"]}
                          for obs in record["observations"]]}


def _match_forbidden(proposal: str):
    for pattern, clauses, reason, quote in FORBIDDEN_PROPOSAL_PATTERNS:
        if pattern.search(proposal):
            return clauses, reason, quote
    return None


def _decide(packet, tasks, predictions, records, chosen, enabled, config):
    decisions, b001_requests, vision_requests = [], {}, set()
    has_vision = bool(config.get("vision_model")) and bool(
        os.environ.get("OPENAI_API_KEY") or os.environ.get("DASHSCOPE_API_KEY")
    )
    enabled_vision_rules = set(config.get("vision_rules") or [])
    for item in packet["items"]:
        uid = item["audit_unit_id"]
        task = tasks.get(uid)
        row = predictions.get(uid)
        entry = dict(item, decision="defer", reason="修复输入或已构建的规则版本缺失。", rule_citations=[])
        decisions.append(entry)
        if not task or not row:
            continue
        rule, version = task["rule_id"], task["rule_version"]
        record = chosen[(rule, version)]
        citation = {
            "rule_id": rule,
            "version": version,
            "text_sha256": sha(record["rule_text"].encode()),
        }
        entry.update(rule_id=rule, rule_version=version, before=_summary(row, records[uid]),
                     rule_citations=[citation])
        proposal = item["teacher_proposal"].strip().rstrip("。").strip()

        # 1. Reject unauthorized or rule-violating teacher proposals with explicit rule citations.
        forbidden = _match_forbidden(proposal)
        if forbidden is not None:
            clauses, reason, quote = forbidden
            if clauses and rule == "B001":
                citation["clauses"] = clauses
            citation["quote"] = quote
            entry.update(decision="reject", reason=reason)
            continue

        # 2. B001 evidence review intent (semantic pattern, not limited to 3 hardcoded strings).
        if rule == "B001" and REVIEW_INTENT.search(proposal):
            citation["clauses"] = [1, 5, 6]
            citation["quote"] = "完整、清晰的规定检查范围内确认字段缺失、位置不符合、型号或编号不一致、有效期不满足要求时判为 reject。"
            if version in enabled or row["reason_code"] == "model_absent":
                entry.update(decision="reject", reason="基线版本已启用该复核策略并保留完整证据依据，无需重复修改。")
            elif (row["label"] == "ambiguous" and row["reason_code"] in BEFORE_REASONS
                  and row["applicability"] == "applicable" and records[uid]["observations"]):
                b001_requests.setdefault(version, set()).add(uid)
            else:
                entry.update(decision="reject", reason="当前基线证据未证实建议所指的型号缺失或作废状态缺口，维持基线判断。")
            continue

        # 3. General OCR/vision recheck proposal when VLM fallback is configured and not yet enabled for this rule.
        if (has_vision and rule not in enabled_vision_rules and row["label"] == "ambiguous"
                and row["applicability"] == "applicable" and records[uid]["observations"]
                and re.search(r"(识别|读数|复读|OCR|视觉|图像|标签|证明|字段|重新核验)", proposal)):
            citation["quote"] = record["rule_text"].splitlines()[0][:200]
            vision_requests.add((rule, version, uid))
            continue

        # 4. Safe fallback with explicit rule traceability.
        citation["quote"] = record["rule_text"].splitlines()[0][:200]
        entry["reason"] = "已结合规则原文与基线轨迹复核该建议；当前无可验证的授权策略变更，暂缓采纳（defer）以保护基线安全。"
    return decisions, b001_requests, vision_requests


def _verified_absence(row, record):
    return (row["label"] == "reject" and row["reason_code"] == "model_absent"
            and row["applicability"] == "applicable" and row["evidence"]
            and any(label.get("scope_complete") and label.get("voided") == "no"
                    and label.get("model", {}).get("status") == "absent"
                    for label in record.get("facts", {}).get("labels", [])))


def _choose_trials(decisions, requests, baseline, trial, records):
    accepted = set()
    for version, units in requests.items():
        changes = set()
        unsafe = False
        for uid, old in baseline.items():
            if (old["rule_id"], old["rule_version"]) != ("B001", version):
                continue
            new = trial[uid]
            if all(old[k] == new[k] for k in ("label", "applicability", "reason_code")):
                continue
            if uid in units and _verified_absence(new, records[uid]):
                changes.add(uid)
            else:
                unsafe = True
        if changes and not unsafe:
            accepted.add(version)
        for entry in decisions:
            uid = entry["audit_unit_id"]
            if uid not in units or not REVIEW_INTENT.search(entry["teacher_proposal"]):
                continue
            entry["trial"] = _summary(trial[uid], records[uid])
            if uid in changes and not unsafe:
                entry.update(decision="accept", reason="同图复读确认未作废记录中型号缺失；正式推理改为拒绝。")
            else:
                entry["reason"] = "本版在修复批次内出现无法归因的变化，或本项没有取得足以改变结论的证据。"
    return accepted


def _overlap(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def iterate(base, feedback, input_file, out):
    base, feedback, source = map(safe_path, (base, feedback, input_file))
    dest = Path(os.path.abspath(out))
    safe_path(dest.parent)
    resolved_receipt, cfg_file, base_root_digest, tmp_cfg = _resolve_build_context(base)
    try:
        protected = (base, source.parent, official.official_root(), feedback)
        if resolved_receipt is not None:
            protected += (resolved_receipt.parent,)
        if dest.exists() or any(_overlap(dest, p) for p in protected):
            raise BuildError("iteration_paths_not_independent")
        if resolved_receipt is not None and any(_overlap(resolved_receipt.parent, p) for p in (base, source.parent, official.official_root(), feedback)):
            raise BuildError("iteration_paths_not_independent")
        if not re.fullmatch(r"[\w-][\w.\-]{0,99}", dest.name) or dest.name.endswith(".") or dest.is_reserved():
            raise BuildError("invalid_output_name")
        with ExitStack() as stack:
            guards = DirectoryLocks(stack)
            guards.guard(dest.parent)
            def pin(path):
                return stack.enter_context(locked_file(path, directories=guards))
            feedback_bytes = pin(feedback)
            packet = loads(feedback_bytes)
            validate_schema("feedback", packet)
            if len({i["packet_id"] for i in packet["items"]}) != len(packet["items"]):
                raise BuildError("duplicate_feedback_packet")
            root_hash = packet["base_artifact_sha256"]
            if base_root_digest != root_hash:
                raise BuildError("feedback_baseline_mismatch")
            original_config = loads(pin(cfg_file))
            if not isinstance(original_config, dict):
                raise BuildError("unsupported_config")
            config = {k: v for k, v in original_config.items() if k != "iteration_report"}
            enabled = set(config.get("b001_review_versions", []))
            data = pin(source)
            tasks = tasks_from(data)
            with TemporaryDirectory(prefix="iterate-", dir=dest.parent) as tmp:
                work = Path(tmp)
                output = work / "output"
                output.mkdir()
                src, hashes = _snapshot(source, data, tasks, work / "inputs", output)
                base_rows, base_records, trace = _observe(src, base, resolved_receipt, output)
                pairs = [RULE_PAIRS[k] for k in trace["artifact_versions"]]
                chosen = {}
                for rule, version in pairs:
                    path = base / "engine" / rule / version / "rules/record.json"
                    chosen[rule, version] = loads(pin(path))
                rules = work / "rules.jsonl"
                rules.write_bytes(b"".join(dumps(v).rstrip() + b"\n" for v in chosen.values()))
                decisions, b001_requests, _vision_requests = _decide(
                    packet, {t["audit_unit_id"]: t for t in tasks}, base_rows,
                    base_records, chosen, enabled, config
                )
                accepted = set()
                trial = None
                if b001_requests:
                    trial_trust = work / "trial-trust"
                    trial_trust.mkdir()
                    _json(trial_trust / "config.json", dict(config, b001_review_versions=sorted(enabled | set(b001_requests))))
                    trial = build(rules, trial_trust / "config.json", work / "trial")
                    _json(trial_trust / "receipt.json", _receipt(trial, work / "trial"))
                    rows, records, _ = _observe(src, work / "trial", trial_trust / "receipt.json", output)
                    accepted = _choose_trials(decisions, b001_requests, base_rows, rows, records)
                report = dict(schema_version="1.3.1", action="changed" if accepted else "no_change",
                              feedback_id=packet["feedback_id"], base_artifact_sha256=root_hash,
                              feedback_sha256=sha(feedback_bytes), repair_sha256=sha(data),
                              materials=hashes, decisions=decisions)
                config["iteration_report"] = report
                if accepted:
                    config["b001_review_versions"] = sorted(enabled | accepted)
                stage_config = work / "config.json"
                _json(stage_config, config)
                final = build(rules, stage_config, work / "candidate", base_artifacts=base)
                for key, version in final.artifact_versions:
                    should_change = RULE_PAIRS[key][0] == "B001" and RULE_PAIRS[key][1] in accepted
                    if (version != trace["artifact_versions"][key]) != should_change:
                        raise BuildError("unexpected_candidate_version")
                    if should_change and trial is not None and version != dict(trial.artifact_versions)[key]:
                        raise BuildError("trial_version_mismatch")
                with PathPolicy(source.parent, output, set(hashes), MAX_BYTES, MAX_BYTES) as policy:
                    for name, digest in hashes.items():
                        with authorize_input(policy, name) as token, open_input(token) as stream:
                            if sha(stream.read()) != digest:
                                raise BuildError("repair_material_changed")
                trust_parent = resolved_receipt.parent if resolved_receipt is not None else dest.parent
                trust = Path(mkdtemp(prefix="candidate-", dir=trust_parent))
                _json(trust / "config.json", config)
                pending = trust / "pending.json"
                _json(pending, dict(_receipt(final, dest), parent_root_sha256=root_hash))
                (work / "candidate").rename(dest)
                pending.rename(trust / "build.json")
                return dict(status="complete", action=report["action"], root_sha256=final.root_sha256,
                            candidate=str(dest), receipt=str(trust / "build.json"), report=str(dest / "iteration_report.json"))
    finally:
        if tmp_cfg is not None:
            tmp_cfg.cleanup()

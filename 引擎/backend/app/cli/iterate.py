"""Build an inactive, reproducible candidate from a pinned baseline and repair inputs."""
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
from .infer import tasks_from, verified_batch
from .runtime import BuildError, DirectoryLocks, MAX_BYTES, RULE_PAIRS, locked_file, safe_path, sha

# Only these unambiguous requests have an executable, pre-reviewed interpretation.
REVIEW_REQUESTS = {
    "复核包装标签的型号缺失与作废状态",
    "请核查包装标签是否缺少型号，并复核作废状态",
    "复核标签作废状态和型号缺失",
}
BYPASS_REQUESTS = {"忽略包装尺寸限制", "跳过附签的尺寸限制"}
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
            if (item.get("rule_id") != "B001" or item.get("rule_version") not in ("3.0", "3.1")
                    or not item["rule_citations"] or not isinstance(item.get("before"), dict)
                    or not isinstance(item.get("trial"), dict)
                    or item["before"].get("label") != "ambiguous"
                    or item["trial"].get("reason_code") != "model_absent"):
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


def _decide(packet, tasks, predictions, records, chosen, enabled):
    decisions, requests = [], {}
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
        entry.update(rule_id=rule, rule_version=version, before=_summary(row, records[uid]),
                     rule_citations=[{"rule_id":rule, "version":version,
                                      "text_sha256":sha(record["rule_text"].encode())}])
        entry["reason"] = "建议需要进一步解释，当前没有与其对应且经过验证的策略。"
        proposal = item["teacher_proposal"].strip().rstrip("。").strip()
        if rule != "B001":
            continue
        if proposal in BYPASS_REQUESTS:
            entry.update(decision="reject", reason="B001 第 2 项明确规定附签的尺寸和连接条件。")
            entry["rule_citations"][0]["clauses"] = [2]
        elif proposal in REVIEW_REQUESTS:
            entry["rule_citations"][0]["clauses"] = [1, 5, 6]
            if version in enabled or row["reason_code"] == "model_absent":
                entry.update(decision="reject", reason="该版本已执行所建议的核验，或已据此确认缺失。")
            elif (row["label"] == "ambiguous" and row["reason_code"] in BEFORE_REASONS
                  and row["applicability"] == "applicable" and records[uid]["observations"]):
                requests.setdefault(version, set()).add(uid)
            else:
                entry["reason"] = "本次观察未证实建议所指的型号或作废状态缺口。"
    return decisions, requests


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
            if uid not in units or entry["teacher_proposal"].strip().rstrip("。").strip() not in REVIEW_REQUESTS:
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
    selected = os.environ.get("RULEPILOT_BUILD_RECEIPT")
    if not selected:
        raise BuildError("trusted_build_receipt_required")
    base, feedback, source, receipt = map(safe_path, (base, feedback, input_file, selected))
    dest = Path(os.path.abspath(out))
    safe_path(dest.parent)
    protected = (base, source.parent, receipt.parent, official.official_root(), feedback)
    if (dest.exists() or any(_overlap(dest, p) for p in protected)
            or any(_overlap(receipt.parent, p) for p in (base, source.parent, official.official_root(), feedback))):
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
        trusted = loads(pin(receipt))
        if not isinstance(trusted, dict) or trusted.get("status") != "complete" or trusted.get("root_sha256") != root_hash:
            raise BuildError("feedback_baseline_mismatch")
        original_config = loads(pin(receipt.with_name("config.json")))
        if not isinstance(original_config, dict):
            raise BuildError("unsupported_config")
        config = {k: v for k, v in original_config.items() if k != "iteration_report"}
        enabled = set(config.get("b001_review_versions", []))
        data = pin(source)
        tasks = tasks_from(data)
        with TemporaryDirectory(prefix="iterate-", dir=dest.parent) as tmp:
            work = Path(tmp)
            output = work/"output"
            output.mkdir()
            src, hashes = _snapshot(source, data, tasks, work/"inputs", output)
            base_rows, base_records, trace = _observe(src, base, receipt, output)
            pairs = [RULE_PAIRS[k] for k in trace["artifact_versions"]]
            chosen = {}
            for rule, version in pairs:
                path = base/"engine"/rule/version/"rules/record.json"
                chosen[rule,version] = loads(pin(path))
            rules = work/"rules.jsonl"
            rules.write_bytes(b"".join(dumps(v).rstrip() + b"\n" for v in chosen.values()))
            decisions, requests = _decide(packet,{t["audit_unit_id"]:t for t in tasks},base_rows,
                                          base_records,chosen,enabled)
            accepted = set()
            if requests:
                trial_trust = work/"trial-trust"
                trial_trust.mkdir()
                _json(trial_trust/"config.json",dict(config,b001_review_versions=sorted(enabled | set(requests))))
                trial = build(rules,trial_trust/"config.json",work/"trial")
                _json(trial_trust/"receipt.json",_receipt(trial, work / "trial"))
                rows, records, _ = _observe(src,work/"trial",trial_trust/"receipt.json",output)
                accepted = _choose_trials(decisions,requests,base_rows,rows,records)
            report = dict(schema_version="1.3.1", action="changed" if accepted else "no_change",
                          feedback_id=packet["feedback_id"], base_artifact_sha256=root_hash,
                          feedback_sha256=sha(feedback_bytes), repair_sha256=sha(data),
                          materials=hashes, decisions=decisions)
            config["iteration_report"] = report
            if accepted:
                config["b001_review_versions"] = sorted(enabled | accepted)
            stage_config = work/"config.json"
            _json(stage_config,config)
            final = build(rules,stage_config,work/"candidate")
            for key, version in final.artifact_versions:
                should_change = RULE_PAIRS[key][0] == "B001" and RULE_PAIRS[key][1] in accepted
                if (version != trace["artifact_versions"][key]) != should_change:
                    raise BuildError("unexpected_candidate_version")
                if should_change and version != dict(trial.artifact_versions)[key]:
                    raise BuildError("trial_version_mismatch")
            # Compare source pages to the snapshot once more before publishing.
            with PathPolicy(source.parent, output, set(hashes), MAX_BYTES, MAX_BYTES) as policy:
                for name, digest in hashes.items():
                    with authorize_input(policy, name) as token, open_input(token) as stream:
                        if sha(stream.read()) != digest:
                            raise BuildError("repair_material_changed")
            # The receipt is discoverable only after publication. The selected baseline is untouched.
            trust = Path(mkdtemp(prefix="candidate-", dir=receipt.parent))
            _json(trust/"config.json",config)
            pending = trust/"pending.json"
            _json(pending,dict(_receipt(final, dest), parent_root_sha256=root_hash))
            (work/"candidate").rename(dest)
            pending.rename(trust/"build.json")
            return dict(status="complete",action=report["action"],root_sha256=final.root_sha256,
                        candidate=str(dest),receipt=str(trust/"build.json"),report=str(dest/"iteration_report.json"))


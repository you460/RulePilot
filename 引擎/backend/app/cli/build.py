"""Deterministic B001 artifacts; strict publication and externally pinned loading."""
from contextlib import ExitStack
import csv
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import stat

from app.protocol.io import loads, read_jsonl
from . import official
from .runtime import (ARTIFACT_KEYS, RULE_FACTS_CONTRACTS, RULE_PAIRS, BuildError, DirectoryLocks, capture_runtime, read_bytes,
                      locked_file, safe_path, verify_runtime, executor_description)

@dataclass(frozen=True)
class BuildResult:
    path: str
    root_sha256: str
    artifact_versions: tuple[tuple[str, str], ...]
    reused: bool

@dataclass(frozen=True)
class LoadedBuild:
    root_sha256: str
    artifact_versions: tuple[tuple[str, str], ...]
    runtime_verified: bool
    def executor_id(self, version, rule_id="B001"):
        if ARTIFACT_KEYS.get((rule_id, version)) not in dict(self.artifact_versions):
            raise BuildError("version_not_in_build")
        return executor_description(rule_id, version)["executor_id"]

def _canonical(public):
    records = {}
    for source in sorted(set(official.RULE_FILES.values())):
        for row in read_jsonl(io.BytesIO(public[source]), check=lambda row, line: None):
            pair = (row["rule_id"], row["version"])
            if pair in ARTIFACT_KEYS and official.RULE_FILES[row["rule_id"]] == source:
                records[ARTIFACT_KEYS[pair]] = row
    return records


def _inputs(rules, config, public):
    canonical = _canonical(public)
    supplied = read_jsonl(io.BytesIO(read_bytes(rules)), check=lambda row, line: None)
    chosen = {}
    for row in supplied:
        if type(row) is not dict or (row.get("rule_id"), row.get("version")) not in ARTIFACT_KEYS:
            raise BuildError("unsupported_rule_or_version")
        version = ARTIFACT_KEYS[row["rule_id"], row["version"]]
        if version in chosen and chosen[version] != row:
            raise BuildError("conflicting_duplicate_rule")
        if row != canonical[version]:
            raise BuildError("rule_not_pinned_official_record")
        chosen[version] = row
    if not chosen:
        raise BuildError("missing_rules")
    return chosen, _config(config, public)

def _config(path, public):
    raw = loads(read_bytes(path))
    if type(raw) is not dict or set(raw) - {"general", "supplement", "build_label", "b001_review_versions", "iteration_report", "vision_model", "vision_rules"}:
        raise BuildError("unsupported_config")
    label = raw.get("build_label", "")
    if type(label) is not str or len(label) > 64:
        raise BuildError("invalid_build_label")
    result = {"build_label": label, "profile": "b001-fixed-runtime-v1"}
    if "vision_model" in raw:
        if raw["vision_model"] != "qwen3.6-plus":
            raise BuildError("unsupported_vision_model")
        result["vision_model"] = raw["vision_model"]
    if "vision_rules" in raw:
        rules = raw["vision_rules"]
        if ("vision_model" not in raw or not isinstance(rules, list) or not rules
                or any(rule not in ("B001", "R003", "R007", "R014", "R031", "R039", "R045", "R047", "R049", "R055") for rule in rules)
                or len(set(rules)) != len(rules)):
            raise BuildError("invalid_vision_rules")
        result["vision_rules"] = sorted(rules)
    if "b001_review_versions" in raw:
        versions = raw["b001_review_versions"]
        if (not isinstance(versions, list) or any(v not in ("3.0", "3.1") for v in versions)
                or len(set(versions)) != len(versions)):
            raise BuildError("invalid_b001_review_versions")
        result["b001_review_versions"] = sorted(versions)
    if "iteration_report" in raw:
        from .iterate import validate_report
        validate_report(raw["iteration_report"])
        result["iteration_report"] = raw["iteration_report"]
    for key, name in (("general", "01_规则包/规则总则.md"),
                      ("supplement", "01_规则包/规则口径补充说明.md")):
        text = public[name].decode("utf-8")
        if key in raw and raw[key] != text:
            raise BuildError("rule_config_not_official", key)
        result[key] = text
    return result

def _plan(chosen, config, runtime, public, tool):
    """Independent files preserve original records; no generated or inferred rule prose."""
    files, versions = {}, {}
    construction = {}
    encode = lambda x: tool.canonical(x) + b"\n"
    common = config.copy()
    review_versions = common.pop("b001_review_versions", [])
    vision_rules = common.pop("vision_rules", ["R007", "R047"])
    vision_model = common.pop("vision_model", None)
    report = common.pop("iteration_report", None)
    if any(version not in chosen for version in review_versions):
        raise BuildError("review_version_not_in_build")
    for key, record in sorted(chosen.items()):
        rule, version = RULE_PAIRS[key]
        prefix = f"engine/{rule}/{version}/"
        config = dict(common, profile=f"{rule.lower()}-fixed-runtime-v1")
        if rule == "B001" and version in review_versions:
            config["review_evidence"] = True
        if vision_model and rule in vision_rules:
            config["vision_model"] = vision_model
        descriptor = executor_description(record["rule_id"], version)
        identity = {"executor": descriptor, "protocol_version": "1.3.1", "rule": record, "config": config, "runtime": runtime,
                    "official_sources": official.PINS, "binding_format": 2}
        artifact_version = f"cli1-{rule.lower()}-" + version + "-" + tool.digest_obj(identity)
        versions[key] = artifact_version
        files[prefix + "rules/record.json"] = encode(record)
        files[prefix + "rules/general.md"] = public["01_规则包/规则总则.md"]
        files[prefix + "rules/supplement.md"] = public["01_规则包/规则口径补充说明.md"]
        sop = {
            "rule_id": rule, "rule_version": version,
            "source_record_sha256": tool.digest_obj(record), "rule_text": record["rule_text"],
            "rule_text_sha256": tool.digest_bytes(record["rule_text"].encode("utf-8")),
            "source_file": official.RULE_FILES[rule],
            "steps": ["applicability", "special_conflicts", "proven_failure", "uncertainty", "all_satisfied"],
            "source_authority": "rules/record.json",
            "execution": descriptor["entry_point"]}
        policy = {
            "profile": config["profile"], "facts_contract": RULE_FACTS_CONTRACTS[rule] if rule in RULE_FACTS_CONTRACTS else "B001Facts" if rule == "B001" else ("list[FacePage]" if rule in {"R019", "R020"} else "list[PackageFields]" if rule == "R010" else "list[IdField]" if rule=="R013" else "list[CountField]" if rule=="R015" else "list[AddressField]" if rule=="R016" else "list[DateLabel]" if rule=="R017" else "list[BilingualPage]" if rule=="R018" else "list[BatchField]" if rule == "R014" else "list[CarrierPage]" if rule == "R022" else "list[BadgePage]" if rule == "R024" else "list[LabelPage]" if rule in {"R021","R023"} else "list[IdentityPage]" if rule in {"R009","R011","R012"} else "list[Scene]" if rule in {"R001","R004"} else "list[View]" if rule in {"R002","R006"} else "list[CertificatePage]" if rule == "R003" else "list[Placement]" if rule == "R060" else "list[ComponentTable]" if rule == "R050" else "list[CertificateDates]" if rule == "R048" else "list[WeightPage]" if rule == "R041" else "list[LanguagePage]" if rule == "R035" else "list[Mark]" if rule == "R026" else "list[PackageView]" if rule == "R005" else "list[Observation]"),
            "fact_input": config.get("vision_model", "local Windows OCR zh-Hans-CN"),
            "dependency_policy": "exact installed payload and verified source bytes",
            "failure_policy": "fail closed; no implicit fallback",
            "unresolved_boundary": "frozen RuleClarificationRequired preserved" if rule == "B001" else "unknown or incomplete target region",
            "rollout": "no activation or rollback implemented in CLI-1"}
        if rule == "B001":
            from .b001_sop import clauses, construction_policy
            sop["clauses"] = clauses(record, files[prefix + "rules/general.md"].decode("utf-8-sig"),
                                     files[prefix + "rules/supplement.md"].decode("utf-8-sig"))
            policy.update(construction_policy(config))
        files[prefix + "sop/sop.json"] = encode(sop)
        files[prefix + "policy/policy.json"] = encode(policy)
        files[prefix + "engine/executor.json"] = encode({
            **descriptor, "protocol_version": "1.3.1", "binding_format": 2,
            "artifact_version": artifact_version, "config_sha256": tool.digest_obj(config),
            "runtime_sha256": tool.digest_obj(runtime),
            "source_record_sha256": tool.digest_obj(record)})
        files[prefix + "shared/runtime.json"] = encode(runtime)
        files[prefix + "policy/config.json"] = encode(config)
        if rule != "B001":
            # The ledger references only the entry subtree, never its enclosing root.
            inventory = {name: tool.digest_bytes(files[prefix + name]) for name in ENTRY_FILES}
            policy = loads(files[prefix + "policy/policy.json"])
            construction[rule] = {
                "path": prefix.rstrip("/"), "artifact_version": artifact_version,
                "sha256": tool.digest_obj(inventory), "entry_point": descriptor["entry_point"],
                "source_record_sha256": tool.digest_obj(record),
                "shared_capabilities": policy["fact_input"] + " | " + policy["facts_contract"],
            }
    build_key = tool.digest_obj({"artifacts": versions})
    info = {
        "format": "rulepilot-cli1-v1", "status": "complete",
        "rule_versions": sorted(versions), "build_key": build_key,
        "official_sources": official.PINS, "scope": "B001 build, load, offline infer and full-line annotate" if all(RULE_PAIRS[k][0] == "B001" for k in versions) else "manifest-selected offline infer"}
    if construction:
        info["format"] = "rulepilot-cli1-v2"
        info["construction_records"] = construction
        files["ledger.csv"] = _ledger(construction)
    files["build_info.json"] = encode(info)
    if report is not None:
        files["iteration_report.json"] = encode(report)
    return files, versions

def _manifest(root, versions, tool):
    return {"entries": [
        {"rule_id": rule, "rule_version": version, "artifact_version": av,
         "path": f"engine/{rule}/{version}", "sha256": tool.path_digest(root / "engine" / rule / version)}
        for key, av in sorted(versions.items()) for rule, version in [RULE_PAIRS[key]]]}

ENTRY_FILES = (
    "rules/record.json", "rules/general.md", "rules/supplement.md", "sop/sop.json",
    "policy/policy.json", "policy/config.json", "engine/executor.json", "shared/runtime.json",
)
LEDGER_FIELDS = (
    "rule_id", "rule_version", "build_status", "artifact_version", "artifact_sha256",
    "trace_path", "shared_capabilities", "build_seconds", "manual_edit_count", "accuracy", "machine_review_rate",
)


def _ledger(construction):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=LEDGER_FIELDS, lineterminator="\n")
    writer.writeheader()
    for index in range(1, 61):
        rule = f"R{index:03d}"
        row = {"rule_id": rule, "rule_version": "3.0", "build_status": "not_requested"}
        if rule in construction:
            entry = construction[rule]
            row.update(build_status="built", artifact_version=entry["artifact_version"],
                       artifact_sha256=entry["sha256"], trace_path="build_info.json",
                       shared_capabilities=entry["shared_capabilities"])
        writer.writerow(row)
    return output.getvalue().encode("utf-8")


MAX_PAIRS = 62
MAX_FILES = MAX_PAIRS * len(ENTRY_FILES) + 4  # info, manifest, ledger, iteration report
MAX_DIRECTORIES = 434
MAX_ARTIFACT_BYTES = 32 * 1024 * 1024


def _layout(pairs, committed=True, *, report=False):
    if len(pairs) > MAX_PAIRS:
        raise BuildError("artifact_resource_limit")
    files = {f"engine/{rule}/{version}/{suffix}" for rule, version in pairs for suffix in ENTRY_FILES}
    files.add("build_info.json")
    if any(rule != "B001" for rule, version in pairs):
        files.add("ledger.csv")
    if report:
        files.add("iteration_report.json")
    if committed:
        files.add("artifact_manifest.json")
    directories = _directories(files)
    if len(files) > MAX_FILES or len(directories) > MAX_DIRECTORIES:
        raise BuildError("artifact_resource_limit")
    return files, directories


def _scan(root, guards=None, layout=None):
    root = safe_path(root)
    if not root.is_dir():
        raise BuildError("artifact_not_directory")
    allowed_files, allowed_dirs = layout if layout is not None else _layout(ARTIFACT_KEYS)
    paths, directories = {}, set()
    total = 0

    def walk(directory, depth):
        nonlocal total
        if depth > 12:
            raise BuildError("artifact_depth_limit")
        if guards is not None:
            guards.guard(directory)
        with os.scandir(directory) as listing:
            for entry in listing:
                p = Path(entry.path)
                name = p.relative_to(root).as_posix()
                if name == "BUILD_FAILED.json":
                    raise BuildError("incomplete_build")
                if name not in allowed_files and name not in allowed_dirs:
                    raise BuildError("artifact_layout_mismatch")
                # Windows DirEntry.stat can omit identity/link-count fields; use full lstat.
                s = p.lstat()
                if s.st_file_attributes & 0x400:
                    raise BuildError("artifact_reparse_point")
                if stat.S_ISDIR(s.st_mode) and name in allowed_dirs:
                    directories.add(name)
                    walk(p, depth + 1)
                elif stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and name in allowed_files:
                    total += s.st_size
                    if total > MAX_ARTIFACT_BYTES:
                        raise BuildError("artifact_resource_limit")
                    paths[name] = p
                    if len(paths) > MAX_FILES:
                        raise BuildError("artifact_resource_limit")
                else:
                    raise BuildError("artifact_special_file")
    walk(root, 0)
    return paths, directories


def _directories(files):
    return {p.as_posix() for f in files for p in Path(f).parents if p != Path(".")}


def _read_locked(paths, stack, guards):
    data = {}
    remaining = MAX_ARTIFACT_BYTES
    for name, path in paths.items():
        data[name] = stack.enter_context(locked_file(path, limit=remaining, directories=guards))
        remaining -= len(data[name])
    return data


def _check_files(root, expected, tool):
    with ExitStack() as stack:
        guards = DirectoryLocks(stack)
        layout = set(expected), _directories(expected)
        paths, dirs = _scan(root, guards, layout)
        if (set(paths), dirs) != layout:
            raise BuildError("artifact_layout_mismatch")
        actual = _read_locked(paths, stack, guards)
        if actual != expected:
            raise BuildError("artifact_content_mismatch")
        # Compare a strict scandir inventory with the unmodified official scanner.
        inventory = tool.inventory(root)
        if inventory != {name: tool.digest_bytes(data) for name, data in actual.items()}:
            raise BuildError("artifact_inventory_mismatch")
        digest = tool.path_digest(root)
        after, after_dirs = _scan(root, guards, layout)
        if set(after) != set(paths) or after_dirs != dirs:
            raise BuildError("artifact_collection_changed")
        return digest

def load_build(directory, *, config, expected_root_sha256, version=None, rule_id="B001"):
    """Verify now, in a fresh process. Does not hand out a reusable execution lease."""
    loaded, _ = run_verified_build(directory, config=config, expected_root_sha256=expected_root_sha256,
                                   version=version, rule_id=rule_id)
    return loaded


def run_verified_build(directory, *, config, expected_root_sha256, version=None, rule_id="B001", job=None):
    if rule_id not in official.RULE_FILES:
        raise BuildError("unsupported_rule_or_version")
    if type(expected_root_sha256) is not str or not re.fullmatch("[0-9a-f]{64}", expected_root_sha256):
        raise BuildError("trusted_root_digest_required")
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    root = safe_path(directory)
    allowed_files, allowed_dirs = _layout(ARTIFACT_KEYS)
    allowed_files.add("iteration_report.json")
    allowed = allowed_files, allowed_dirs
    paths, _ = _scan(root, layout=allowed)
    if "artifact_manifest.json" not in paths or "build_info.json" not in paths:
        raise BuildError("incomplete_build")
    with ExitStack() as stack:
        guards = DirectoryLocks(stack)
        paths, directories = _scan(root, guards, allowed)
        # Hold all existing files until both byte/hash and executable checks finish.
        data = _read_locked(paths, stack, guards)
        if tool.digest_obj({n: tool.digest_bytes(value) for n, value in data.items()}) != expected_root_sha256:
            raise BuildError("root_digest_mismatch")
        manifest = loads(data["artifact_manifest.json"])
        if type(manifest) is not dict or set(manifest) != {"entries"} or type(manifest["entries"]) is not list:
            raise BuildError("invalid_manifest")
        chosen = {}
        canonical = _canonical(public)
        for e in manifest["entries"]:
            if (type(e) is not dict or set(e) != {"rule_id", "rule_version", "artifact_version", "path", "sha256"}
                    or (e["rule_id"], e["rule_version"]) not in ARTIFACT_KEYS):
                raise BuildError("invalid_manifest_entry")
            rule, v = e["rule_id"], e["rule_version"]
            key = ARTIFACT_KEYS[rule, v]
            if key in chosen or e["path"] != f"engine/{rule}/{v}":
                raise BuildError("manifest_path_or_duplicate")
            chosen[key] = canonical[key]
        if not chosen:
            raise BuildError("missing_rules")
        if version is not None and ARTIFACT_KEYS.get((rule_id, version)) not in chosen:
            raise BuildError("version_not_in_build")
        has_report = "iteration_report.json" in paths
        info = loads(data["build_info.json"])
        if not isinstance(info, dict):
            raise BuildError("invalid_build_info")
        if ("ledger.csv" not in data and any(RULE_PAIRS[k][0] != "B001" for k in chosen)
                and info.get("format") == "rulepilot-cli1-v1"):
            raise BuildError("legacy_build_requires_original_runtime")
        if (set(paths), directories) != _layout([RULE_PAIRS[k] for k in chosen], report=has_report):
            raise BuildError("artifact_layout_mismatch")
        rule, first = RULE_PAIRS[sorted(chosen)[0]]
        runtime = loads(data[f"engine/{rule}/{first}/shared/runtime.json"])
        # Untrusted until the fresh verifier independently fingerprints the actual runtime.
        checked_config = _config(config, public)
        if has_report != ("iteration_report" in checked_config):
            raise BuildError("artifact_layout_mismatch")
        expected, versions = _plan(chosen, checked_config, runtime, public, tool)
        expected["artifact_manifest.json"] = tool.canonical(_manifest(root, versions, tool)) + b"\n"
        digest = _check_files(root, expected, tool)
        if digest != expected_root_sha256:
            raise BuildError("root_digest_mismatch")
        calls = []
        if job is not None:
            vision_rules = checked_config.get("vision_rules", ["R007", "R047"])
            model = checked_config.get("vision_model")
            job = dict(job, vision_model=model, vision_rules=vision_rules,
                       b001_review_versions=checked_config.get("b001_review_versions", []))
            if model and (job.get("qwen_live") or job.get("qwen_local_port")):
                from tempfile import TemporaryDirectory
                from .qwen_gateway import prepare
                verify_runtime(runtime, versions)
                directory = stack.enter_context(TemporaryDirectory())
                enabled = {RULE_PAIRS[k] for k in chosen if RULE_PAIRS[k][0] in vision_rules}
                calls = prepare(job, enabled, model, Path(directory))
                job["qwen_spool"] = directory
        result = (verify_runtime(runtime, versions) if job is None else
                  verify_runtime(runtime, versions, job=job))
        if job is not None:
            result["model_calls"] = calls
        if _check_files(root, expected, tool) != digest:
            raise BuildError("artifact_changed_during_validation")
        return LoadedBuild(digest, tuple(sorted(versions.items())), True), result

def _new_file(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())

def build(rules, config, out):
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    chosen, checked_config = _inputs(rules, config, public)
    runtime, _ = capture_runtime()
    files, versions = _plan(chosen, checked_config, runtime, public, tool)
    layout, _ = _layout([RULE_PAIRS[key] for key in chosen], committed=False, report="iteration_report" in checked_config)
    _layout([RULE_PAIRS[key] for key in chosen], report="iteration_report" in checked_config)
    if set(files) != layout:
        raise BuildError("artifact_layout_mismatch")
    if sum(map(len, files.values())) > MAX_ARTIFACT_BYTES:
        raise BuildError("artifact_resource_limit")
    root = Path(os.path.abspath(out))
    if root == official.official_root() or official.official_root() in root.parents:
        raise BuildError("official_output_forbidden")
    safe_path(root.parent)  # Parent must already exist; never create arbitrary ancestors.
    if not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff][A-Za-z0-9_.\-\u4e00-\u9fff]{0,99}", root.name) or root.name.endswith("."):
        raise BuildError("invalid_output_name")
    if root.name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(1,10)), *("LPT"+str(i) for i in range(1,10))}:
        raise BuildError("reserved_output_name")
    with ExitStack() as stack:
        guards = DirectoryLocks(stack)
        guards.guard(root.parent)
        return _publish(root, files, versions, config, tool, guards)

def _publish(root, files, versions, config, tool, guards):
    if root.exists():
        guards.guard(root)
        try:
            existing = loads(read_bytes(root / "build_info.json"))
            if existing != loads(files["build_info.json"]):
                raise BuildError("existing_build_differs")
            _scan(root, layout=(set(files) | {"artifact_manifest.json"}, _directories(files)))
            digest = tool.path_digest(root)
            loaded = load_build(root, config=config, expected_root_sha256=digest)
        except (OSError, ValueError) as exc:
            raise BuildError("existing_output_refused") from exc
        return BuildResult(str(root), loaded.root_sha256, loaded.artifact_versions, True)
    root.mkdir()  # Exclusive; races fail rather than retry against a different target.
    guards.guard(root)
    identity = root.stat().st_ino
    step = "create_directories"
    try:
        for directory in sorted(_directories(files), key=lambda x: (len(Path(x).parts), x)):
            guards.guard((root / directory).parent)
            (root / directory).mkdir()
            guards.guard(root / directory)
        for name, data in sorted(files.items()):
            step = "write:" + name
            guards.guard((root / name).parent)
            _new_file(root / name, data)
        step = "verify_precommit"
        _check_files(root, files, tool)
        manifest_bytes = tool.canonical(_manifest(root, versions, tool)) + b"\n"
        if sum(map(len, files.values())) + len(manifest_bytes) > MAX_ARTIFACT_BYTES:
            raise BuildError("artifact_resource_limit")
        # Commit last. Missing manifest is always an incomplete, unloadable build.
        _new_file(root / "artifact_manifest.json", manifest_bytes)
        step = "verify_committed_build"
        expected = {**files, "artifact_manifest.json": manifest_bytes}
        digest = _check_files(root, expected, tool)
        loaded = load_build(root, config=config, expected_root_sha256=digest)
        return BuildResult(str(root), loaded.root_sha256, loaded.artifact_versions, False)
    except BaseException as exc:
        # No recursive deletion: leave exact failure evidence, never risk deleting a substituted tree.
        marked = False
        try:
            safe_path(root)
            if root.stat().st_ino == identity:
                _new_file(root / "BUILD_FAILED.json", tool.canonical({
                    "status": "failed", "step": step,
                    "cause": exc.code if isinstance(exc, BuildError) else type(exc).__name__}) + b"\n")
                marked = True
        except (OSError, ValueError):
            pass
        raise BuildError("build_failed_partial_retained",
                         step + "; failure_marker=" + str(marked) + "; no success receipt issued") from exc

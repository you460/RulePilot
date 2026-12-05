"""Deterministic B001 artifacts; strict publication and externally pinned loading."""
from contextlib import ExitStack
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import stat

from app.protocol.io import loads, read_jsonl
from . import official
from .runtime import (ARTIFACT_KEYS, RULE_PAIRS, BuildError, DirectoryLocks, capture_runtime, read_bytes,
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
    if type(raw) is not dict or set(raw) - {"general", "supplement", "build_label"}:
        raise BuildError("unsupported_config")
    label = raw.get("build_label", "")
    if type(label) is not str or len(label) > 64:
        raise BuildError("invalid_build_label")
    result = {"build_label": label, "profile": "b001-fixed-runtime-v1"}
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
    encode = lambda x: tool.canonical(x) + b"\n"
    for key, record in sorted(chosen.items()):
        rule, version = RULE_PAIRS[key]
        prefix = f"engine/{rule}/{version}/"
        config = dict(config, profile=f"{rule.lower()}-fixed-runtime-v1")
        descriptor = executor_description(record["rule_id"], version)
        identity = {"executor": descriptor, "protocol_version": "1.3.1", "rule": record, "config": config, "runtime": runtime,
                    "official_sources": official.PINS, "binding_format": 2}
        artifact_version = f"cli1-{rule.lower()}-" + version + "-" + tool.digest_obj(identity)
        versions[key] = artifact_version
        files[prefix + "rules/record.json"] = encode(record)
        files[prefix + "rules/general.md"] = public["01_规则包/规则总则.md"]
        files[prefix + "rules/supplement.md"] = public["01_规则包/规则口径补充说明.md"]
        files[prefix + "sop/sop.json"] = encode({
            "rule_id": rule, "rule_version": version,
            "source_record_sha256": tool.digest_obj(record), "rule_text": record["rule_text"],
            "rule_text_sha256": tool.digest_bytes(record["rule_text"].encode("utf-8")),
            "source_file": official.RULE_FILES[rule],
            "steps": ["applicability", "special_conflicts", "proven_failure", "uncertainty", "all_satisfied"],
            "source_authority": "rules/record.json",
            "execution": descriptor["entry_point"]})
        files[prefix + "policy/policy.json"] = encode({
            "profile": config["profile"], "facts_contract": "B001Facts" if rule == "B001" else ("list[PackageFields]" if rule == "R010" else "list[BatchField]" if rule == "R014" else "list[LabelPage]" if rule == "R021" else "list[IdentityPage]" if rule in {"R009","R011","R012"} else "list[Scene]" if rule in {"R001","R004"} else "list[View]" if rule in {"R002","R006"} else "list[CertificatePage]" if rule == "R003" else "list[Placement]" if rule == "R060" else "list[ComponentTable]" if rule == "R050" else "list[CertificateDates]" if rule == "R048" else "list[WeightPage]" if rule == "R041" else "list[LanguagePage]" if rule == "R035" else "list[Mark]" if rule == "R026" else "list[PackageView]" if rule == "R005" else "list[Observation]"),
            "fact_input": "local Windows OCR zh-Hans-CN",
            "dependency_policy": "exact installed payload and verified source bytes",
            "failure_policy": "fail closed; no implicit fallback",
            "unresolved_boundary": "frozen RuleClarificationRequired preserved" if rule == "B001" else "unknown or incomplete target region",
            "rollout": "no activation or rollback implemented in CLI-1"})
        files[prefix + "engine/executor.json"] = encode({
            **descriptor, "protocol_version": "1.3.1", "binding_format": 2,
            "artifact_version": artifact_version, "config_sha256": tool.digest_obj(config),
            "runtime_sha256": tool.digest_obj(runtime),
            "source_record_sha256": tool.digest_obj(record)})
        files[prefix + "shared/runtime.json"] = encode(runtime)
        files[prefix + "policy/config.json"] = encode(config)
    build_key = tool.digest_obj({"artifacts": versions})
    files["build_info.json"] = encode({
        "format": "rulepilot-cli1-v1", "status": "complete",
        "rule_versions": sorted(versions), "build_key": build_key,
        "official_sources": official.PINS, "scope": "B001 build, load, offline infer and full-line annotate" if all(RULE_PAIRS[k][0] == "B001" for k in versions) else "manifest-selected offline infer"})
    return files, versions

def _manifest(root, versions, tool):
    return {"entries": [
        {"rule_id": rule, "rule_version": version, "artifact_version": av,
         "path": f"engine/{rule}/{version}", "sha256": tool.path_digest(root / "engine" / rule / version)}
        for key, av in sorted(versions.items()) for rule, version in [RULE_PAIRS[key]]]}

def _scan(root, guards=None):
    root = safe_path(root)
    if not root.is_dir():
        raise BuildError("artifact_not_directory")
    paths, directories = {}, set()
    total = 0
    def walk(directory, depth):
        nonlocal total
        if depth > 12:
            raise BuildError("artifact_depth_limit")
        if guards is not None:
            guards.guard(directory)
        with os.scandir(directory) as listing:
            entries = sorted(list(listing), key=lambda x: x.name)
        for entry in entries:
            if entry.name in (".", "..") or entry.name.endswith((".", " ")) or ":" in entry.name:
                raise BuildError("invalid_artifact_name")
            # Windows DirEntry.stat can omit identity/link-count fields; use full lstat.
            s = Path(entry.path).lstat()
            if s.st_file_attributes & 0x400:
                raise BuildError("artifact_reparse_point")
            p = Path(entry.path)
            name = p.relative_to(root).as_posix()
            if stat.S_ISDIR(s.st_mode):
                directories.add(name)
                walk(p, depth + 1)
            elif stat.S_ISREG(s.st_mode) and s.st_nlink == 1:
                total += s.st_size
                paths[name] = p
                if len(paths) > 128 or total > 32 * 1024 * 1024:
                    raise BuildError("artifact_resource_limit")
            else:
                raise BuildError("artifact_special_file")
    walk(root, 0)
    return paths, directories

def _directories(files):
    return {p.as_posix() for f in files for p in Path(f).parents if p != Path(".")}

def _check_files(root, expected, tool):
    with ExitStack() as stack:
        guards = DirectoryLocks(stack)
        paths, dirs = _scan(root, guards)
        if set(paths) != set(expected) or dirs != _directories(expected):
            raise BuildError("artifact_layout_mismatch")
        actual = {name: stack.enter_context(locked_file(path, directories=guards)) for name, path in paths.items()}
        if actual != expected:
            raise BuildError("artifact_content_mismatch")
        # Compare a strict scandir inventory with the unmodified official scanner.
        inventory = tool.inventory(root)
        if inventory != {name: tool.digest_bytes(data) for name, data in actual.items()}:
            raise BuildError("artifact_inventory_mismatch")
        digest = tool.path_digest(root)
        after, after_dirs = _scan(root, guards)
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
    paths, _ = _scan(root)
    if "artifact_manifest.json" not in paths or "build_info.json" not in paths:
        raise BuildError("incomplete_build")
    with ExitStack() as stack:
        guards = DirectoryLocks(stack)
        paths, _ = _scan(root, guards)
        # Hold all existing files until both byte/hash and executable checks finish.
        data = {n: stack.enter_context(locked_file(p, directories=guards)) for n, p in paths.items()}
        if tool.path_digest(root) != expected_root_sha256:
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
        rule, first = RULE_PAIRS[sorted(chosen)[0]]
        runtime = loads(data[f"engine/{rule}/{first}/shared/runtime.json"])
        # Untrusted until the fresh verifier independently fingerprints the actual runtime.
        expected, versions = _plan(chosen, _config(config, public), runtime, public, tool)
        expected["artifact_manifest.json"] = tool.canonical(_manifest(root, versions, tool)) + b"\n"
        digest = _check_files(root, expected, tool)
        if digest != expected_root_sha256:
            raise BuildError("root_digest_mismatch")
        result = (verify_runtime(runtime, versions) if job is None else
                  verify_runtime(runtime, versions, job=job))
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
            _scan(root)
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

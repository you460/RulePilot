"""Exact rule-level AST dependency graph and transitive change-impact analysis."""
import ast
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"

# Core infrastructure shared by every rule's build/verify/infer lifecycle.
SHARED_CORE_FILES = (
    "backend/app/__init__.py",
    "backend/app/rules/__init__.py",
    "backend/app/protocol/__init__.py",
    "backend/app/protocol/errors.py",
    "backend/app/protocol/io.py",
    "backend/app/protocol/official.py",
    "backend/app/protocol/validation.py",
    "backend/app/security/__init__.py",
    "backend/app/security/path_policy.py",
    "backend/app/cli/__init__.py",
    "backend/app/cli/official.py",
    "backend/app/cli/media_loader.py",
    "backend/app/cli/dependency_graph.py",
    "backend/app/cli/rule_params.py",
    "backend/app/cli/universal_annotate.py",
    "docs/a1-official-files.json",
    "backend/requirements.txt",
    "backend/requirements.lock.txt",
)

# Multi-rule routers whose function bodies lazily dispatch across all 61 rules;
# we resolve each rule's own entry points instead of traversing all router branches.
ROUTER_MODULES = {
    "app.cli.r007",
    "app.cli.runtime",
    "app.cli.infer",
    "app.cli.build",
    "app.cli.annotate",
    "app.cli.iterate",
    "app.cli.__main__",
}

# Non-Python companion assets attached to specific modules.
COMPANION_ASSETS = {
    "backend/app/cli/b001_extract.py": ("backend/app/cli/windows_ocr.ps1",),
    "backend/app/cli/b001_proof_glyph.py": ("backend/app/cli/b001_proof_glyph.ps1",),
    "backend/app/cli/model_glyph.py": ("backend/app/cli/model_glyph.ps1",),
    "backend/app/cli/r007_print.py": ("backend/app/cli/r007_print.ps1",),
    "backend/app/cli/r050.py": ("backend/app/cli/r050_glyphs.ps1",),
}

# Exact rule-to-entry-module bindings (evaluator + extractor modules).
RULE_ROOT_MODULES = {
    "B001": ("app.rules.b001", "app.cli.b001_sop", "app.cli.b001_extract",
             "app.cli.b001_surface", "app.cli.b001_proof_glyph", "app.cli.b001_visual_review"),
    "R001": ("app.rules.r001", "app.cli.f01_boundary"),
    "R002": ("app.rules.r002", "app.cli.f01_views"),
    "R003": ("app.rules.r003", "app.cli.r003"),
    "R004": ("app.rules.r004", "app.cli.f01_boundary"),
    "R005": ("app.rules.r005", "app.cli.r005"),
    "R006": ("app.rules.r006", "app.cli.f01_views"),
    "R007": ("app.rules.advanced_f02", "app.cli.f02_card", "app.cli.r007_print"),
    "R008": ("app.rules.advanced_f02", "app.cli.r008", "app.cli.f02_card"),
    "R009": ("app.rules.r009", "app.cli.f02_identity", "app.cli.r009_serial"),
    "R010": ("app.rules.r010", "app.cli.r010", "app.cli.f02_card"),
    "R011": ("app.rules.r011", "app.cli.f02_identity", "app.cli.r011_proof", "app.cli.r011_document"),
    "R012": ("app.rules.r012", "app.cli.f02_identity", "app.cli.f02_card"),
    "R013": ("app.rules.r013", "app.cli.r013"),
    "R014": ("app.rules.r014", "app.cli.r014"),
    "R015": ("app.rules.r015", "app.cli.r015"),
    "R016": ("app.rules.r016", "app.cli.r016"),
    "R017": ("app.rules.r017", "app.cli.r017"),
    "R018": ("app.rules.r018", "app.cli.r018"),
    "R019": ("app.rules.r019", "app.cli.f04_faces"),
    "R020": ("app.rules.r020", "app.cli.f04_faces"),
    "R021": ("app.rules.r021", "app.cli.r021"),
    "R022": ("app.rules.r022", "app.cli.f04_geometry"),
    "R023": ("app.rules.r023", "app.cli.r021"),
    "R024": ("app.rules.r024", "app.cli.f04_geometry"),
    "R025": ("app.rules.r025", "app.cli.f05_shapes"),
    "R026": ("app.rules.r026", "app.cli.r026"),
    "R027": ("app.rules.r027", "app.cli.f05_shapes"),
    "R028": ("app.rules.r028", "app.cli.f05_measure"),
    "R029": ("app.rules.r029", "app.cli.f05_shapes"),
    "R030": ("app.rules.r030", "app.cli.f05_measure"),
    "R031": ("app.rules.r031", "app.cli.f06_warn"),
    "R032": ("app.rules.r032", "app.cli.f06_warn"),
    "R033": ("app.rules.r033", "app.cli.f06_steps"),
    "R034": ("app.rules.r034", "app.cli.f06_steps"),
    "R035": ("app.rules.r035", "app.cli.r035"),
    "R036": ("app.rules.r036", "app.cli.f06_warn"),
    "R037": ("app.rules.r037", "app.cli.f07_units"),
    "R038": ("app.rules.r038", "app.cli.f07_units"),
    "R039": ("app.rules.r039", "app.cli.f07_units", "app.cli.height_review"),
    "R040": ("app.rules.r040", "app.cli.f07_parts"),
    "R041": ("app.rules.r041", "app.cli.r041"),
    "R042": ("app.rules.r042", "app.cli.f07_parts"),
    "R043": ("app.rules.r043", "app.cli.f08_fields"),
    "R044": ("app.rules.r044", "app.cli.f08_status"),
    "R045": ("app.rules.r045", "app.cli.f08_fields"),
    "R046": ("app.rules.r046", "app.cli.f08_status"),
    "R047": ("app.rules.r047", "app.cli.f08_fields", "app.cli.version_reread"),
    "R048": ("app.rules.r048", "app.cli.r048"),
    "R049": ("app.rules.r049", "app.cli.f09_identity"),
    "R050": ("app.rules.r050", "app.cli.r050"),
    "R051": ("app.rules.r051", "app.cli.f09_spec"),
    "R052": ("app.rules.r052", "app.cli.f09_spec"),
    "R053": ("app.rules.r053", "app.cli.f09_identity"),
    "R054": ("app.rules.r054", "app.cli.f09_identity"),
    "R055": ("app.rules.r055", "app.cli.f10_condition"),
    "R056": ("app.rules.r056", "app.cli.f10_condition"),
    "R057": ("app.rules.r057", "app.cli.f10_boundary"),
    "R058": ("app.rules.r058", "app.cli.f10_condition"),
    "R059": ("app.rules.r059", "app.cli.f10_boundary"),
    "R060": ("app.rules.r060", "app.cli.r060"),
}


def _module_to_relpath(module_name: str) -> str | None:
    parts = module_name.split(".")
    if not parts or parts[0] != "app":
        return None
    py = BACKEND.joinpath(*parts).with_suffix(".py")
    if py.is_file():
        return "backend/" + py.relative_to(BACKEND).as_posix()
    pkg = BACKEND.joinpath(*parts) / "__init__.py"
    if pkg.is_file():
        return "backend/" + pkg.relative_to(BACKEND).as_posix()
    return None


def _direct_app_imports(module_name: str) -> tuple[str, ...]:
    rel = _module_to_relpath(module_name)
    if rel is None:
        return ()
    path = ROOT / rel
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return ()
    pkg_parts = module_name.split(".")[:-1]
    if rel.endswith("/__init__.py"):
        pkg_parts = module_name.split(".")
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("app."):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                prefix = ".".join(base)
                target = f"{prefix}.{node.module}" if node.module else prefix
            else:
                target = node.module or ""
            if target.startswith("app"):
                if _module_to_relpath(target):
                    found.add(target)
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    sub = f"{target}.{alias.name}" if target else alias.name
                    if _module_to_relpath(sub):
                        found.add(sub)
    return tuple(sorted(found))


@lru_cache(maxsize=128)
def rule_project_files(rule_id: str) -> tuple[str, ...]:
    """Return exact sorted transitive project files for one rule."""
    if rule_id not in RULE_ROOT_MODULES:
        raise KeyError(f"Unknown rule_id: {rule_id}")
    visited_modules = set()
    queue = list(RULE_ROOT_MODULES[rule_id])
    files = set(SHARED_CORE_FILES)
    while queue:
        mod = queue.pop()
        if mod in visited_modules or mod in ROUTER_MODULES:
            continue
        visited_modules.add(mod)
        rel = _module_to_relpath(mod)
        if rel:
            files.add(rel)
            for asset in COMPANION_ASSETS.get(rel, ()):
                if (ROOT / asset).is_file():
                    files.add(asset)
        for nxt in _direct_app_imports(mod):
            if nxt not in visited_modules and nxt not in ROUTER_MODULES:
                queue.append(nxt)
    return tuple(sorted(files))


def full_dependency_graph() -> dict[str, list[str]]:
    """Map every rule_id to its sorted transitive project files."""
    return {rid: list(rule_project_files(rid)) for rid in sorted(RULE_ROOT_MODULES)}


def rule_runtime(full_runtime: dict, rule_id: str) -> dict:
    """Slice the full verified runtime dictionary to only files required by rule_id."""
    allowed = {"project/" + rel for rel in rule_project_files(rule_id)}
    sliced_files = {
        k: v
        for k, v in full_runtime["files"].items()
        if not k.startswith("project/") or k in allowed
    }
    return {
        "format": full_runtime["format"],
        "rule_id": rule_id,
        "python": full_runtime["python"],
        "platform": full_runtime["platform"],
        "dependencies": full_runtime["dependencies"],
        "project_dependencies": list(rule_project_files(rule_id)),
        "files": sliced_files,
    }


def affected_rules_for_files(changed_files: list[str] | set[str]) -> list[str]:
    """Compute exact transitive affected rules for any set of changed project-relative paths."""
    normalized = {f.replace("\\", "/").removeprefix("project/") for f in changed_files}
    impacted = []
    for rid in sorted(RULE_ROOT_MODULES):
        if normalized & set(rule_project_files(rid)):
            impacted.append(rid)
    return impacted


def b001_version_diff(params_30: dict, params_31: dict) -> dict:
    """Structured change-impact analysis between B001 3.0 and 3.1."""
    changed = {}
    unchanged = []
    for key in sorted(set(params_30) | set(params_31)):
        if params_30.get(key) != params_31.get(key):
            changed[key] = {"3.0": params_30.get(key), "3.1": params_31.get(key)}
        else:
            unchanged.append(key)
    reused_capabilities = [
        "applicability_check",
        "model_normalization",
        "material_number_format",
        "certificate_matching",
        "gregorian_date_closed_interval",
        "active_record_conflict_priority",
    ]
    updated_capabilities = ["carrier_size_threshold_decision"] if "carrier_threshold_mm" in changed else []
    return {
        "rule_id": "B001",
        "from_version": "3.0",
        "to_version": "3.1",
        "changed_parameters": changed,
        "unchanged_parameters": unchanged,
        "reused_capabilities": reused_capabilities,
        "updated_capabilities": updated_capabilities,
    }

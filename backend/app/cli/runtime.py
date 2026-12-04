"""Fixed-runtime fingerprint and fresh-process verified-byte loading (Windows)."""
from contextlib import ExitStack, contextmanager
import base64
import ctypes
from ctypes import wintypes
import hashlib
import importlib.abc
import importlib.machinery
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from functools import lru_cache
from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]
EXECUTORS = {("B001", "3.0"): 100, ("B001", "3.1"): 80}
VERSIONS = {version: mm for (_, version), mm in EXECUTORS.items()}


def executor_description(rule_id, version):
    if (rule_id, version) not in EXECUTORS:
        raise BuildError("unsupported_rule_or_version")
    return {"rule_id": rule_id, "rule_version": version, "threshold_mm": EXECUTORS[rule_id, version],
            "executor_id": "rulepilot.b001." + version, "entry_point": "app.rules.b001:evaluate_b001"}

DISTRIBUTIONS = ("pydantic", "pydantic_core", "annotated_types", "typing_extensions",
                 "typing_inspection", "jsonschema", "attrs", "jsonschema_specifications",
                 "referencing", "rpds_py", "idna")
PROJECT_FILES = (
    "backend/app/__init__.py", "backend/app/rules/__init__.py",
    "backend/app/rules/b001.py", "backend/app/rules/b001_facts.py",
    "backend/app/rules/b001_normalization.py", "backend/app/protocol/__init__.py",
    "backend/app/protocol/errors.py", "backend/app/protocol/io.py",
    "backend/app/protocol/official.py", "backend/app/protocol/validation.py",
    "docs/a1-official-files.json", "backend/requirements.txt", "backend/requirements.lock.txt",
    "backend/app/cli/__init__.py", "backend/app/cli/__main__.py",
    "backend/app/cli/runtime.py", "backend/app/cli/official.py", "backend/app/cli/build.py",
)
MAX_BYTES = 64 * 1024 * 1024

class BuildError(ValueError):
    def __init__(self, code, detail=""):
        self.code, self.detail = code, detail
        super().__init__(code + (": " + detail if detail else ""))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def safe_path(path):
    path = Path(os.path.abspath(path))
    for part in (*reversed(path.parents), path):
        s = part.lstat()
        if s.st_file_attributes & 0x400:
            raise BuildError("reparse_point")
    return path

@lru_cache(maxsize=1)
def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                             ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetFileInformationByHandleEx.restype = wintypes.BOOL
    return k

class DirectoryLocks:
    """Pin ancestors against rename/delete during a bounded verification operation."""
    def __init__(self, stack):
        self.stack, self.paths = stack, set()
    def guard(self, directory):
        directory = Path(os.path.abspath(directory))
        for p in (*reversed(directory.parents), directory):
            key = os.path.normcase(str(p))
            if key in self.paths:
                continue
            if p != p.anchor and any(c in p.name for c in (":", "\\", "\x00")):
                raise BuildError("invalid_path_component")
            k = _kernel()
            h = k.CreateFileW(str(p), 0x80, 3, None, 3, 0x02200000, None)
            if h == ctypes.c_void_p(-1).value:
                raise OSError(ctypes.get_last_error(), "directory lock unavailable")
            self.stack.callback(k.CloseHandle, h)
            class Tag(ctypes.Structure):
                _fields_ = [("attributes", wintypes.DWORD), ("tag", wintypes.DWORD)]
            info = Tag()
            if not k.GetFileInformationByHandleEx(h, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise OSError(ctypes.get_last_error(), "directory inspection failed")
            if not info.attributes & 0x10 or info.attributes & 0x400:
                raise BuildError("directory_reparse_or_type")
            self.paths.add(key)

@contextmanager
def locked_file(path, limit=MAX_BYTES, directories=None):
    """Hold a read handle denying ordinary writes/deletion; no token/handle escapes."""
    if sys.platform != "win32":
        raise BuildError("windows_runtime_required")
    path = Path(os.path.abspath(path))
    if directories is None:
        safe_path(path)
    else:
        directories.guard(path.parent)
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise BuildError("nonregular_or_hardlinked_file")
    k = _kernel()
    handle = k.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), "read lock unavailable")
    import msvcrt
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        k.CloseHandle(handle)
        raise
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        if (actual.st_dev, actual.st_ino) != (s.st_dev, s.st_ino) or actual.st_file_attributes & 0x400:
            raise BuildError("file_identity_changed")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise BuildError("file_size_limit")
        yield data
        end = os.fstat(stream.fileno())
        if (end.st_size, end.st_mtime_ns, end.st_ino) != (actual.st_size, actual.st_mtime_ns, actual.st_ino):
            raise BuildError("file_changed")

def read_bytes(path):
    with locked_file(path) as data:
        return data

def distribution_payload(distribution):
    """Reject unlisted package resources without reading their contents."""
    if not distribution.files:
        raise BuildError("dependency_inventory_missing")
    declared = {}
    for item in distribution.files:
        if ".." in item.parts or "__pycache__" in item.parts or item.suffix in (".pyc", ".pyo"):
            continue
        declared[item.as_posix()] = Path(distribution.locate_file(item))
    actual = set()
    for top in sorted({Path(n).parts[0] for n in declared}):
        base = Path(distribution.locate_file(top))
        if base.is_dir():
            for directory, dirs, names in os.walk(base, onerror=lambda e: (_ for _ in ()).throw(e)):
                safe_path(directory)
                dirs[:] = sorted(n for n in dirs if n != "__pycache__")
                for name in names:
                    p = Path(directory) / name
                    if p.suffix not in (".pyc", ".pyo"):
                        actual.add(top + "/" + p.relative_to(base).as_posix())
        else:
            actual.add(top)
    if actual != set(declared):
        raise BuildError("dependency_file_collection_changed")
    return declared

def runtime_files():
    """Fixed code allowlist + installed dependency payloads; never inspect credentials."""
    paths = {"project/" + p: ROOT / p for p in PROJECT_FILES}
    versions = {}
    for name in DISTRIBUTIONS:
        d = importlib.metadata.distribution(name)
        versions[name] = d.version
        for rel, path in distribution_payload(d).items():
            paths["dependency/" + name + "/" + rel] = path
    base = Path(sys.base_prefix)
    paths["python/executable"] = Path(sys.executable)
    for folder in (base / "Lib", base / "DLLs"):
        if not folder.is_dir():
            raise BuildError("python_layout_unsupported")
        for directory, dirs, names in os.walk(folder, onerror=lambda e: (_ for _ in ()).throw(e)):
            dirs[:] = sorted(x for x in dirs if x not in ("site-packages", "__pycache__"))
            for name in sorted(names):
                p = Path(directory) / name
                if p.suffix.lower() in (".py", ".pyd", ".dll"):
                    paths["python/" + p.relative_to(base).as_posix()] = p
    for p in base.glob("python*.dll"):
        paths["python/" + p.name] = p
    if len(paths) > 8192:
        raise BuildError("runtime_file_budget")
    return paths, versions

def capture_runtime(stack=None):
    own = stack is None
    stack = stack or ExitStack()
    try:
        paths, versions = runtime_files()
        directories = DirectoryLocks(stack)
        hashes, buffers = {}, {}
        for key, path in sorted(paths.items()):
            data = stack.enter_context(locked_file(path, directories=directories))
            hashes[key] = sha(data)
            buffers[os.path.normcase(str(path.resolve()))] = data
        return {"format": 1, "python": sys.version, "platform": sys.platform,
                "dependencies": versions, "files": hashes}, buffers
    finally:
        if own:
            stack.close()

class VerifiedLoader(importlib.machinery.SourceFileLoader):
    def __init__(self, name, filename, buffers, loaded):
        super().__init__(name, filename)
        self.buffers, self.loaded = buffers, loaded
    def get_code(self, fullname):
        data = self.buffers[os.path.normcase(str(Path(self.path).resolve()))]
        self.loaded[fullname] = sha(data)
        return compile(data, self.path, "exec", dont_inherit=True)
    def set_data(self, path, data, **kwargs):
        raise BuildError("bytecode_write_forbidden")

class VerifiedFinder(importlib.abc.MetaPathFinder):
    def __init__(self, buffers):
        self.buffers, self.loaded = buffers, {}
    def find_spec(self, fullname, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.origin is None:
            return spec
        origin = os.path.normcase(str(Path(spec.origin).resolve()))
        if origin not in self.buffers:
            raise BuildError("unverified_import", fullname)
        if spec.origin.endswith(".py"):
            spec.loader = VerifiedLoader(fullname, spec.origin, self.buffers, self.loaded)
        elif isinstance(spec.loader, importlib.machinery.ExtensionFileLoader):
            # Native payload remains locked throughout import and probe.
            self.loaded[fullname] = sha(self.buffers[origin])
        else:
            raise BuildError("unsupported_import_loader", fullname)
        return spec

def threshold_sample(version, size):
    """Synthetic attached-tag facts for the real frozen evaluator."""
    materials, observations = [], []
    for key, kind, role in (("tag", "package", "package_photos"), ("doc", "certificate", "certificate_pages")):
        src = {"material_id": key, "page_index": 1}
        materials.append(dict(src, role=role, relative_path=key+".png", media_type="image/png"))
        observations.append(dict(source=src, access="ok", content_kind=kind, source_type="photo", inspection="complete"))
    task = dict(audit_unit_id="cli1-readiness", sample_id="synthetic", rule_id="B001",
                rule_version=version, review_date="2027-01-01", materials=materials,
                metadata=dict(market="Q", category="桌面灯", power_mode="可充电",
                              declared_model="A1", package_longest_edge_mm=size))

    def value(text):
        return {"status": "value", "value": text}

    tag, doc = (obs["source"] for obs in observations)
    shared = dict(scope_complete=True, voided="no", material_number=value("QLAB-123456"))
    label = dict(shared, record_id="L", sources=[tag], model=value("A1"), carrier="fixed_tag",
                 printed_or_pasted=True, attachment="attached", connection_visible=True, connection_source=tag)
    cert = dict(shared, record_id="C", sources=[doc], covered_models_status="value", covered_models=["A1"],
                start_date=value("2026-01-01"), end_date=value("2028-01-01"))
    return task, dict(materials=observations, labels=[label], certificates=[cert])


def forbid_service_io(event, args):
    if event in ("sqlite3.connect", "socket.connect", "socket.getaddrinfo"):
        raise BuildError("service_io_forbidden", event)


def probe(packet):
    sys.addaudithook(forbid_service_io)
    if sys.version_info[:3] != (3, 12, 14) or any(n == "app" or n.startswith("app.") for n in sys.modules):
        raise BuildError("fresh_python_31214_required")
    if any("site-packages" in str(getattr(m, "__file__", "")).lower()
           for m in tuple(sys.modules.values())):
        raise BuildError("preloaded_dependency_forbidden")
    with ExitStack() as stack:
        actual, buffers = capture_runtime(stack)
        if actual != packet["runtime"]:
            raise BuildError("runtime_binding_mismatch")
        finder = VerifiedFinder(buffers)
        sys.meta_path.insert(0, finder)
        sys.path.insert(0, str(ROOT / "backend"))
        try:
            from app.rules import b001
            if b001.THRESHOLDS != VERSIONS or "app.rules.b001" not in finder.loaded:
                raise BuildError("executor_binding_mismatch")
            verified = []
            for version, artifact_version in packet["artifacts"].items():
                if version not in VERSIONS:
                    raise BuildError("unsupported_version")
                descriptor = executor_description("B001", version)
                threshold = descriptor["threshold_mm"]
                for size, label in ((threshold - 1, "pass"), (threshold, "reject")):
                    task, facts = threshold_sample(version, size)
                    report = b001.evaluate_b001(task, facts, artifact_version=artifact_version,
                                               trace_id="cli1-readiness")
                    row = report.prediction
                    expected = {"execution_status": "completed", "label": label,
                                "applicability": "applicable", "rule_id": "B001",
                                "rule_version": version, "artifact_version": artifact_version}
                    if any(row.get(k) != v for k, v in expected.items()):
                        raise BuildError("executor_selection_mismatch", version)
                    if label == "reject" and row["reason_code"] != "tag_not_allowed_at_size":
                        raise BuildError("executor_threshold_mismatch", version)
                verified.append({**descriptor, "artifact_version": artifact_version,
                                 "boundary_sizes_mm": [threshold - 1, threshold]})
            after_paths, after_versions = runtime_files()
            if set(after_paths) != set(actual["files"]) or after_versions != actual["dependencies"]:
                raise BuildError("runtime_collection_changed_during_probe")
            return {"verified": verified, "loaded_modules": finder.loaded,
                    "mode": "fresh-process-verified-source-bytes", "probe_only": True}
        finally:
            sys.meta_path.remove(finder)

def verify_runtime(runtime, artifacts):
    data = read_bytes(Path(__file__))
    key = "project/backend/app/cli/runtime.py"
    if sha(data) != runtime["files"].get(key):
        raise BuildError("runtime_loader_changed")
    packet = {"runtime": runtime, "artifacts": artifacts,
              "bootstrap": base64.b64encode(data).decode("ascii"), "bootstrap_sha256": sha(data),
              "filename": str(Path(__file__).resolve())}
    bootstrap = (
        "import sys,json,base64,hashlib,types;"
        "p=json.loads(sys.stdin.buffer.read(8388609));"
        "b=base64.b64decode(p['bootstrap']);"
        "assert hashlib.sha256(b).hexdigest()==p['bootstrap_sha256'];"
        "m=types.ModuleType('cli1_verified_runtime');m.__file__=p['filename'];"
        "sys.modules[m.__name__]=m;exec(compile(b,m.__file__,'exec'),m.__dict__);"
        "print(json.dumps(m.probe(p),ensure_ascii=False))"
    )
    try:
        result = subprocess.run([sys.executable, "-I", "-B", "-c", bootstrap],
                                input=json.dumps(packet).encode("utf-8"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    except subprocess.TimeoutExpired as exc:
        raise BuildError("runtime_probe_timeout") from exc
    if result.returncode:
        # Do not echo arbitrary subprocess diagnostics / local paths to CLI clients.
        raise BuildError("runtime_probe_failed", "isolated verifier exited nonzero")
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise BuildError("runtime_probe_invalid_response") from exc

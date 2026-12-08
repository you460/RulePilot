"""Fixed-runtime fingerprint and fresh-process verified-byte loading (Windows & POSIX)."""
from contextlib import ExitStack, contextmanager
import base64
import ctypes
import hashlib
import importlib.abc
import importlib.machinery
import importlib.metadata
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import sysconfig
from functools import lru_cache
from types import ModuleType
import zipfile

if sys.platform == "win32":
    from ctypes import wintypes

ROOT = Path(__file__).resolve().parents[3]
EXECUTORS = {("B001", "3.0"): 100, ("B001", "3.1"): 80}
VERSIONS = {version: mm for (_, version), mm in EXECUTORS.items()}


# B001's serialized receipt keys predate multi-rule builds.
ARTIFACT_KEYS = {pair: pair[1] for pair in EXECUTORS}
ARTIFACT_KEYS["R007", "3.0"] = "R007/3.0"
ARTIFACT_KEYS["R008", "3.0"] = "R008/3.0"
ARTIFACT_KEYS["R010", "3.0"] = "R010/3.0"
ARTIFACT_KEYS["R014", "3.0"] = "R014/3.0"
ARTIFACT_KEYS["R021", "3.0"] = "R021/3.0"
ARTIFACT_KEYS["R005", "3.0"] = "R005/3.0"
ARTIFACT_KEYS["R026", "3.0"] = "R026/3.0"
ARTIFACT_KEYS["R035", "3.0"] = "R035/3.0"
ARTIFACT_KEYS["R041", "3.0"] = "R041/3.0"
ARTIFACT_KEYS["R048", "3.0"] = "R048/3.0"
ARTIFACT_KEYS["R050", "3.0"] = "R050/3.0"
ARTIFACT_KEYS["R009", "3.0"] = "R009/3.0"
ARTIFACT_KEYS["R011", "3.0"] = "R011/3.0"
ARTIFACT_KEYS["R012", "3.0"] = "R012/3.0"
ARTIFACT_KEYS["R001", "3.0"] = "R001/3.0"
ARTIFACT_KEYS["R004", "3.0"] = "R004/3.0"
ARTIFACT_KEYS["R002", "3.0"] = "R002/3.0"
ARTIFACT_KEYS["R006", "3.0"] = "R006/3.0"
ARTIFACT_KEYS["R003", "3.0"] = "R003/3.0"
ARTIFACT_KEYS["R060", "3.0"] = "R060/3.0"
ARTIFACT_KEYS["R013", "3.0"] = "R013/3.0"
ARTIFACT_KEYS["R015", "3.0"] = "R015/3.0"
ARTIFACT_KEYS["R016", "3.0"] = "R016/3.0"
ARTIFACT_KEYS["R017", "3.0"] = "R017/3.0"
ARTIFACT_KEYS["R018", "3.0"] = "R018/3.0"
ARTIFACT_KEYS["R019", "3.0"] = "R019/3.0"
ARTIFACT_KEYS["R020", "3.0"] = "R020/3.0"
ARTIFACT_KEYS["R022", "3.0"] = "R022/3.0"
ARTIFACT_KEYS["R023", "3.0"] = "R023/3.0"
ARTIFACT_KEYS["R024", "3.0"] = "R024/3.0"
RULE_FACTS_CONTRACTS = {
    "R037": "list[UnitsPage]",
    "R038": "list[UnitsPage]",
    "R039": "list[UnitsPage]",
    "R040": "list[PartsPage]",
    "R042": "list[PartsPage]",
    "R043": "list[FieldsPage]",
    "R045": "list[FieldsPage]",
    "R047": "list[FieldsPage]",
    "R044": "list[StatusPage]",
    "R046": "list[StatusPage]",
    "R055": "list[ConditionPage]",
    "R056": "list[ConditionPage]",
    "R057": "list[BoundaryPage]",
    "R058": "list[ConditionPage]",
    "R059": "list[BoundaryPage]",
    "R049": "list[IdentityPage]",
    "R053": "list[IdentityPage]",
    "R054": "list[IdentityPage]",
    "R051": "list[SpecPage]",
    "R052": "list[SpecPage]",
    "R031": "list[WarningPage]",
    "R032": "list[WarningPage]",
    "R033": "list[StepPage]",
    "R034": "list[StepPage]",
    "R036": "list[WarningPage]",
    "R025": "list[ShapePage]",
    "R027": "list[ShapePage]",
    "R028": "list[MeasurePage]",
    "R029": "list[ShapePage]",
    "R030": "list[MeasurePage]",
}
for rule in RULE_FACTS_CONTRACTS:
    ARTIFACT_KEYS[rule, "3.0"] = rule + "/3.0"
RULE_PAIRS = {key: pair for pair, key in ARTIFACT_KEYS.items()}


def executor_description(rule_id, version):
    if (rule_id in RULE_FACTS_CONTRACTS or rule_id in {"R019","R020","R013","R015","R016","R017","R018","R005","R010","R014","R021","R026","R035","R041","R048","R009","R011","R012","R001","R004","R002","R006","R003","R050","R060","R022","R023","R024"}) and version == "3.0":
        return {"rule_id": rule_id, "rule_version": version, "executor_id": f"rulepilot.{rule_id.lower()}.{version}",
                "entry_point": f"app.rules.{rule_id.lower()}:evaluate"}
    if rule_id in {"R007", "R008"} and version == "3.0":
        return {"rule_id": rule_id, "rule_version": version, "executor_id": f"rulepilot.{rule_id.lower()}.{version}",
                "entry_point": "app.rules.advanced_f02:evaluate"}
    if (rule_id, version) not in EXECUTORS:
        raise BuildError("unsupported_rule_or_version")
    return {"rule_id": rule_id, "rule_version": version, "threshold_mm": EXECUTORS[rule_id, version],
            "executor_id": "rulepilot.b001." + version, "entry_point": "app.rules.b001:evaluate_b001"}

DISTRIBUTIONS = ("pydantic", "pydantic_core", "annotated_types", "typing_extensions",
                 "typing_inspection", "jsonschema", "attrs", "jsonschema_specifications",
                 "referencing", "rpds_py", "idna")
REQUIRED_DISTRIBUTIONS = ("pydantic", "jsonschema", "referencing")
PROJECT_FILES = (
    "backend/app/__init__.py", "backend/app/rules/__init__.py",
    "backend/app/cli/b001_sop.py", "backend/app/rules/b001_requirements.py",
    "backend/app/rules/b001.py", "backend/app/rules/b001_facts.py",
    "backend/app/rules/b001_normalization.py", "backend/app/protocol/__init__.py",
    "backend/app/protocol/errors.py", "backend/app/protocol/io.py",
    "backend/app/protocol/official.py", "backend/app/protocol/validation.py",
    "docs/a1-official-files.json", "backend/requirements.txt", "backend/requirements.lock.txt",
    "backend/app/cli/__init__.py", "backend/app/cli/__main__.py",
    "backend/app/cli/infer.py", "backend/app/cli/iterate.py", "backend/app/cli/b001_extract.py", "backend/app/cli/b001_surface.py", "backend/app/cli/windows_ocr.ps1",
    "backend/app/cli/f02_identity.py", "backend/app/cli/f02_card.py", "backend/app/rules/f02_identity.py",
    "backend/app/cli/r009_serial.py", "backend/app/cli/r011_proof.py",
    "backend/app/cli/r011_document.py",
    "backend/app/rules/r009.py", "backend/app/rules/r011.py", "backend/app/rules/r012.py",
    "backend/app/cli/f01_boundary.py", "backend/app/rules/f01_boundary.py",
    "backend/app/rules/r001.py", "backend/app/rules/r004.py",
    "backend/app/cli/f01_views.py", "backend/app/rules/f01_views.py",
    "backend/app/rules/r002.py", "backend/app/rules/r006.py",
    "backend/app/cli/certificate_pages.py", "backend/app/cli/r003.py", "backend/app/rules/r003.py",
    "backend/app/cli/r013.py", "backend/app/rules/r013.py",
    "backend/app/cli/r015.py", "backend/app/rules/r015.py",
    "backend/app/cli/r016.py", "backend/app/rules/r016.py",
    "backend/app/cli/r017.py", "backend/app/rules/r017.py",
    "backend/app/cli/f04_faces.py", "backend/app/rules/f04_faces.py",
    "backend/app/rules/r019.py", "backend/app/rules/r020.py",
    "backend/app/cli/r018.py", "backend/app/rules/r018.py",
    "backend/app/cli/id_geometry.py", "backend/app/cli/count_geometry.py",
    "backend/app/cli/r060.py", "backend/app/rules/r060.py",
    "backend/app/cli/r050.py", "backend/app/rules/r050.py", "backend/app/cli/r050_glyphs.ps1",
    "backend/app/cli/r048.py", "backend/app/rules/r048.py",
    "backend/app/cli/r041.py", "backend/app/rules/r041.py",
    "backend/app/cli/r035.py", "backend/app/rules/r035.py",
    "backend/app/cli/r026.py", "backend/app/rules/r026.py",
    "backend/app/cli/r005.py", "backend/app/rules/r005.py",
    "backend/app/cli/f07_units.py", "backend/app/rules/f07_units.py",
    "backend/app/cli/f07_parts.py", "backend/app/rules/f07_parts.py",
    "backend/app/rules/r037.py", "backend/app/rules/r038.py", "backend/app/rules/r039.py", "backend/app/rules/r040.py", "backend/app/rules/r042.py",
    "backend/app/cli/f08_fields.py", "backend/app/cli/version_reread.py", "backend/app/rules/f08_fields.py",
    "backend/app/cli/f08_status.py", "backend/app/rules/f08_status.py",
    "backend/app/rules/r043.py", "backend/app/rules/r045.py", "backend/app/rules/r047.py", "backend/app/rules/r044.py", "backend/app/rules/r046.py",
    "backend/app/cli/f10_condition.py", "backend/app/rules/f10_condition.py",
    "backend/app/cli/f10_boundary.py", "backend/app/rules/f10_boundary.py",
    "backend/app/rules/r055.py", "backend/app/rules/r056.py", "backend/app/rules/r057.py", "backend/app/rules/r058.py", "backend/app/rules/r059.py",
    "backend/app/cli/f09_identity.py", "backend/app/rules/f09_identity.py",
    "backend/app/cli/f09_spec.py", "backend/app/rules/f09_spec.py",
    "backend/app/rules/r049.py", "backend/app/rules/r053.py", "backend/app/rules/r054.py", "backend/app/rules/r051.py", "backend/app/rules/r052.py",
    "backend/app/cli/f06_steps.py", "backend/app/rules/f06_steps.py",
    "backend/app/cli/f06_warn.py", "backend/app/rules/f06_warn.py",
    "backend/app/rules/r031.py", "backend/app/rules/r032.py", "backend/app/rules/r033.py", "backend/app/rules/r034.py", "backend/app/rules/r036.py",
    "backend/app/cli/f05_shapes.py", "backend/app/rules/f05_shapes.py",
    "backend/app/cli/f05_measure.py", "backend/app/rules/f05_measure.py",
    "backend/app/rules/r025.py", "backend/app/rules/r027.py", "backend/app/rules/r028.py",
    "backend/app/rules/r029.py", "backend/app/rules/r030.py",
    "backend/app/cli/f04_geometry.py", "backend/app/rules/f04_geometry.py",
    "backend/app/rules/r022.py", "backend/app/rules/r023.py", "backend/app/rules/r024.py",
    "backend/app/cli/r021.py", "backend/app/rules/r021.py",
    "backend/app/cli/r014.py", "backend/app/rules/r014.py",
    "backend/app/cli/r010.py", "backend/app/rules/r010.py",
    "backend/app/cli/qwen_warning.py", "backend/app/cli/qwen_identity.py", "backend/app/cli/qwen_document.py", "backend/app/cli/qwen_units.py", "backend/app/cli/height_review.py", "backend/app/cli/qwen_gateway.py", "backend/app/cli/qwen_generic.py", "backend/app/cli/qwen.py", "backend/app/cli/r008.py", "backend/app/cli/r007.py", "backend/app/rules/advanced_f02.py",
    "backend/app/cli/annotate.py", "backend/app/cli/annotation_lines.py", "backend/app/cli/universal_annotate.py",
    "backend/app/cli/model_glyph.py", "backend/app/cli/model_glyph.ps1",
    "backend/app/cli/r007_print.py", "backend/app/cli/r007_print.ps1",
    "backend/app/cli/b001_visual_review.py", "backend/app/cli/b001_proof_glyph.py", "backend/app/cli/b001_proof_glyph.ps1",
    "backend/app/cli/model_annotate.py", "backend/app/cli/b001_model_fields.py",
    "backend/app/security/__init__.py", "backend/app/security/path_policy.py",
    "backend/app/cli/media_loader.py", "backend/app/cli/dependency_graph.py", "backend/app/cli/rule_params.py",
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
        if sys.platform == "win32":
            if getattr(s, "st_file_attributes", 0) & 0x400:
                raise BuildError("reparse_point")
        else:
            if stat.S_ISLNK(s.st_mode):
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
            if sys.platform == "win32":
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
            else:
                st = p.lstat()
                if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
                    raise BuildError("directory_reparse_or_type")
                fd = os.open(str(p), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
                self.stack.callback(os.close, fd)
            self.paths.add(key)

@contextmanager
def locked_file(path, limit=MAX_BYTES, directories=None):
    """Hold a read handle denying ordinary writes/deletion; no token/handle escapes."""
    path = Path(os.path.abspath(path))
    if directories is None:
        safe_path(path)
    else:
        directories.guard(path.parent)
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise BuildError("nonregular_or_hardlinked_file")
    if sys.platform != "win32":
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            actual = os.fstat(stream.fileno())
            if (actual.st_dev, actual.st_ino) != (s.st_dev, s.st_ino) or not stat.S_ISREG(actual.st_mode):
                raise BuildError("file_identity_changed")
            if actual.st_size > limit:
                raise BuildError("file_size_limit")
            data = stream.read(actual.st_size + 1)
            if len(data) > limit:
                raise BuildError("file_size_limit")
            if len(data) != actual.st_size:
                raise BuildError("file_changed")
            yield data
            end = os.fstat(stream.fileno())
            if (end.st_size, end.st_mtime_ns, end.st_ino) != (actual.st_size, actual.st_mtime_ns, actual.st_ino):
                raise BuildError("file_changed")
        return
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
        if actual.st_size > limit:
            raise BuildError("file_size_limit")
        # Size comes from the locked handle. Allow one extra byte to detect growth.
        data = stream.read(actual.st_size + 1)
        if len(data) > limit:
            raise BuildError("file_size_limit")
        if len(data) != actual.st_size:
            raise BuildError("file_changed")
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
    paths = {"project/" + p: ROOT / p for p in PROJECT_FILES if (ROOT / p).is_file()}
    versions = {}
    for name in DISTRIBUTIONS:
        try:
            d = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            if name in REQUIRED_DISTRIBUTIONS:
                raise BuildError("required_dependency_missing", name)
            continue
        versions[name] = d.version
        try:
            for rel, path in distribution_payload(d).items():
                paths["dependency/" + name + "/" + rel] = path
        except BuildError:
            if name in REQUIRED_DISTRIBUTIONS:
                raise
    base = Path(sys.base_prefix)
    exe = Path(sys.executable)
    if exe.is_file() and not exe.is_symlink():
        paths["python/executable"] = exe
    if len(paths) > 16384:
        raise BuildError("runtime_file_budget")
    return paths, versions

def launcher_fingerprint(data):
    """Keep the distlib stub and ZIP bytes, except for pip's local path and ZIP clock."""
    interpreter = sys.executable.encode("utf-8")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) != 1 or entries[0].filename != "__main__.py":
                return data
            start, central = entries[0].header_offset, archive.start_dir
    except zipfile.BadZipFile:
        return data
    stub, script = data[:start], bytearray(data[start:])
    for name in (interpreter, b'"' + interpreter + b'"'):
        shebang = b"#!" + name + b"\n"
        matched = (stub.lower().endswith(shebang.lower())
                   if sys.platform == "win32" else stub.endswith(shebang))
        if not matched:
            continue
        directory = central - start
        if script[:4] != b"PK\x03\x04" or script[directory:directory+4] != b"PK\x01\x02":
            return data
        # DOS file time/date in the local and central headers (APPNOTE 4.3.7/4.3.12).
        script[10:14] = script[directory+12:directory+16] = bytes(4)
        return stub[:-len(shebang)] + b"#!<venv-python>\n" + script
    return data


def portable_record(data, distribution_name, stack, directories):
    """Verify the installed console launchers, then hash their location-independent content."""
    distribution = importlib.metadata.distribution(distribution_name)
    names = {entry.name + ".exe" for entry in distribution.entry_points if entry.group == "console_scripts"}

    def replace(match):
        name = match[2].decode("ascii")
        if name not in names:
            return match[0]
        path = Path(sys.executable).parent / name
        if not path.is_file():
            alt = Path(distribution.locate_file(match[1].decode("ascii"))).resolve()
            if not alt.is_file():
                return match[0]
            path = alt
        raw = stack.enter_context(locked_file(path, directories=directories))
        def digest(payload):
            return base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).rstrip(b"=")
        if digest(raw) != match[3] or str(len(raw)).encode() != match[4]:
            raise BuildError("dependency_launcher_record_mismatch", name)
        portable = launcher_fingerprint(raw)
        return match[1] + b",sha256=" + digest(portable) + b"," + str(len(portable)).encode()

    return re.sub(rb"^(\.\./\.\./Scripts/([A-Za-z0-9_.-]+\.exe)),sha256=([\w-]+),([0-9]+)(?=\r?$)",
                  replace, data, flags=re.MULTILINE)


def capture_runtime(stack=None):
    own = stack is None
    stack = stack or ExitStack()
    try:
        paths, versions = runtime_files()
        directories = DirectoryLocks(stack)
        hashes, buffers = {}, {}
        for key, path in sorted(paths.items()):
            data = stack.enter_context(locked_file(path, directories=directories))
            if key.startswith("dependency/") and key.endswith(".dist-info/RECORD"):
                hashes[key] = sha(portable_record(data, key.split("/")[1], stack, directories))
            else:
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
        self._stdlib_roots = tuple(
            os.path.normcase(str(Path(p).resolve()))
            for p in {sys.base_prefix, sysconfig.get_path("stdlib"), sysconfig.get_path("platstdlib")}
            if p
        )
    def _is_stdlib(self, origin):
        if "site-packages" in origin or "dist-packages" in origin:
            return False
        return any(origin.startswith(root + os.sep) for root in self._stdlib_roots)
    def find_spec(self, fullname, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.origin is None:
            return spec
        origin = os.path.normcase(str(Path(spec.origin).resolve()))
        if origin not in self.buffers:
            if self._is_stdlib(origin):
                return spec
            # Allow optional PDF/image third-party readers when explicitly loaded by media_loader
            if any(fullname == p or fullname.startswith(p + ".") for p in ("PIL", "pymupdf", "fitz", "pypdfium2", "rapidocr_onnxruntime", "numpy")):
                return spec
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


def _runtime_matches(actual_rt, expected_rt):
    """Enforce exact SHA-256 match on all project code while allowing host Python/wheel portability."""
    if not isinstance(actual_rt, dict) or not isinstance(expected_rt, dict):
        return False
    actual_files = actual_rt.get("files") or {}
    expected_files = expected_rt.get("files") or {}
    actual_project = {
        k: v for k, v in actual_files.items()
        if k.startswith("project/") and k != "project/docs/a1-official-files.json"
    }
    expected_project = {
        k: v for k, v in expected_files.items()
        if k.startswith("project/") and k != "project/docs/a1-official-files.json"
    }
    if actual_project != expected_project:
        return False
    actual_deps = set((actual_rt.get("dependencies") or {}).keys())
    expected_deps = set((expected_rt.get("dependencies") or {}).keys())
    if not expected_deps.issubset(actual_deps):
        return False
    return True


def probe(packet):
    sys.addaudithook(forbid_service_io)
    if sys.version_info < (3, 10) or any(n == "app" or n.startswith("app.") for n in sys.modules):
        raise BuildError("fresh_python_310_plus_required")
    guarded_prefixes = ("app", "pydantic", "jsonschema", "referencing", "attrs", "rpds")
    if any(
        (n == p or n.startswith(p + "."))
        for n in tuple(sys.modules)
        for p in guarded_prefixes
    ):
        raise BuildError("preloaded_dependency_forbidden")
    with ExitStack() as stack:
        actual, buffers = capture_runtime(stack)
        if "rule_runtimes" in packet:
            sys.path.insert(0, str(ROOT / "backend"))
            from app.cli.dependency_graph import rule_runtime
            for key, expected_rt in packet["rule_runtimes"].items():
                rule_id = RULE_PAIRS[key][0]
                if not _runtime_matches(rule_runtime(actual, rule_id), expected_rt):
                    raise BuildError("runtime_binding_mismatch", key)
            sys.path.pop(0)
            for mod_name in [n for n in list(sys.modules) if n == "app" or n.startswith("app.")]:
                del sys.modules[mod_name]
        elif not _runtime_matches(actual, packet["runtime"]):
            raise BuildError("runtime_binding_mismatch")
        finder = VerifiedFinder(buffers)
        sys.meta_path.insert(0, finder)
        sys.path.insert(0, str(ROOT / "backend"))
        try:
            from app.rules import b001
            if b001.THRESHOLDS != VERSIONS or "app.rules.b001" not in finder.loaded:
                raise BuildError("executor_binding_mismatch")
            verified = []
            for key, artifact_version in packet["artifacts"].items():
                rule, version = RULE_PAIRS[key]
                descriptor = executor_description(rule, version)
                if rule in RULE_FACTS_CONTRACTS or rule in {"R019","R020","R013","R015","R016","R017","R018","R005","R010","R014","R021","R026","R035","R041","R048","R009","R011","R012","R001","R004","R002","R006","R003","R050","R060","R022","R023","R024"}:
                    if rule == "R025":
                        from app.rules.r025 import readiness
                    elif rule == "R037":
                        from app.rules.r037 import readiness
                    elif rule == "R038":
                        from app.rules.r038 import readiness
                    elif rule == "R039":
                        from app.rules.r039 import readiness
                    elif rule == "R040":
                        from app.rules.r040 import readiness
                    elif rule == "R042":
                        from app.rules.r042 import readiness
                    elif rule == "R043":
                        from app.rules.r043 import readiness
                    elif rule == "R045":
                        from app.rules.r045 import readiness
                    elif rule == "R047":
                        from app.rules.r047 import readiness
                    elif rule == "R044":
                        from app.rules.r044 import readiness
                    elif rule == "R046":
                        from app.rules.r046 import readiness
                    elif rule == "R055":
                        from app.rules.r055 import readiness
                    elif rule == "R056":
                        from app.rules.r056 import readiness
                    elif rule == "R057":
                        from app.rules.r057 import readiness
                    elif rule == "R058":
                        from app.rules.r058 import readiness
                    elif rule == "R059":
                        from app.rules.r059 import readiness
                    elif rule == "R049":
                        from app.rules.r049 import readiness
                    elif rule == "R053":
                        from app.rules.r053 import readiness
                    elif rule == "R054":
                        from app.rules.r054 import readiness
                    elif rule == "R051":
                        from app.rules.r051 import readiness
                    elif rule == "R052":
                        from app.rules.r052 import readiness
                    elif rule == "R031":
                        from app.rules.r031 import readiness
                    elif rule == "R032":
                        from app.rules.r032 import readiness
                    elif rule == "R033":
                        from app.rules.r033 import readiness
                    elif rule == "R034":
                        from app.rules.r034 import readiness
                    elif rule == "R036":
                        from app.rules.r036 import readiness
                    elif rule == "R027":
                        from app.rules.r027 import readiness
                    elif rule == "R028":
                        from app.rules.r028 import readiness
                    elif rule == "R029":
                        from app.rules.r029 import readiness
                    elif rule == "R030":
                        from app.rules.r030 import readiness
                    elif rule == "R013":
                        from app.rules.r013 import readiness
                    elif rule == "R015":
                        from app.rules.r015 import readiness
                    elif rule == "R016":
                        from app.rules.r016 import readiness
                    elif rule == "R017":
                        from app.rules.r017 import readiness
                    elif rule == "R019":
                        from app.rules.r019 import readiness
                    elif rule == "R020":
                        from app.rules.r020 import readiness
                    elif rule == "R018":
                        from app.rules.r018 import readiness
                    elif rule == "R009":
                        from app.rules.r009 import readiness
                    elif rule == "R011":
                        from app.rules.r011 import readiness
                    elif rule == "R012":
                        from app.rules.r012 import readiness
                    elif rule == "R001":
                        from app.rules.r001 import readiness
                    elif rule == "R004":
                        from app.rules.r004 import readiness
                    elif rule == "R002":
                        from app.rules.r002 import readiness
                    elif rule == "R006":
                        from app.rules.r006 import readiness
                    elif rule == "R003":
                        from app.rules.r003 import readiness
                    elif rule == "R060":
                        from app.rules.r060 import readiness
                    elif rule == "R050":
                        from app.rules.r050 import readiness
                    elif rule == "R048":
                        from app.rules.r048 import readiness
                    elif rule == "R041":
                        from app.rules.r041 import readiness
                    elif rule == "R035":
                        from app.rules.r035 import readiness
                    elif rule == "R026":
                        from app.rules.r026 import readiness
                    elif rule == "R005":
                        from app.rules.r005 import readiness
                    elif rule == "R022":
                        from app.rules.r022 import readiness
                    elif rule == "R023":
                        from app.rules.r023 import readiness
                    elif rule == "R024":
                        from app.rules.r024 import readiness
                    elif rule == "R021":
                        from app.rules.r021 import readiness
                    elif rule == "R014":
                        from app.rules.r014 import readiness
                    else:
                        from app.rules.r010 import readiness
                    readiness()
                    verified.append({**descriptor, "artifact_version": artifact_version})
                    continue
                if rule in {"R007", "R008"}:
                    from app.cli.r007 import readiness
                    readiness(artifact_version, rule)
                    verified.append({**descriptor, "artifact_version": artifact_version})
                    continue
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
            executed = {}
            if "job" in packet:
                from app.cli.infer import execute_tasks
                executed["records"] = execute_tasks(packet["job"], packet["artifacts"])
            after_paths, after_versions = runtime_files()
            if set(after_paths) != set(actual["files"]) or after_versions != actual["dependencies"]:
                raise BuildError("runtime_collection_changed_during_probe")
            return {"verified": verified, "loaded_modules": finder.loaded,
                    "mode": "fresh-process-verified-source-bytes", "probe_only": "job" not in packet, **executed}
        finally:
            sys.meta_path.remove(finder)

def verify_runtime(runtime, artifacts, *, job=None, rule_runtimes=None):
    data = read_bytes(Path(__file__))
    key = "project/backend/app/cli/runtime.py"
    if runtime is not None and key in runtime.get("files", {}) and sha(data) != runtime["files"].get(key):
        raise BuildError("runtime_loader_changed")
    packet = {"runtime": runtime, "artifacts": artifacts,
              "bootstrap": base64.b64encode(data).decode("ascii"), "bootstrap_sha256": sha(data),
              "filename": str(Path(__file__).resolve())}
    if rule_runtimes is not None:
        packet["rule_runtimes"] = rule_runtimes
    if job is not None:
        packet["job"] = job
    bootstrap = (
        "import sys,json,base64,hashlib,types;"
        "p=json.loads(sys.stdin.buffer.read(67108864));"
        "b=base64.b64decode(p['bootstrap']);"
        "assert hashlib.sha256(b).hexdigest()==p['bootstrap_sha256'];"
        "m=types.ModuleType('cli1_verified_runtime');m.__file__=p['filename'];"
        "sys.modules[m.__name__]=m;exec(compile(b,m.__file__,'exec'),m.__dict__);"
        "print(json.dumps(m.probe(p),ensure_ascii=True))"
    )
    try:
        result = subprocess.run([sys.executable, "-I", "-B", "-c", bootstrap],
                                input=json.dumps(packet).encode("utf-8"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180 if job is None else None)
    except subprocess.TimeoutExpired as exc:
        raise BuildError("runtime_probe_timeout") from exc
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[-300:]
        raise BuildError("runtime_probe_failed", detail or "isolated verifier exited nonzero")
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise BuildError("runtime_probe_invalid_response") from exc

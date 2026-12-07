"""Windows/NTFS handle-based capabilities. Host policy only; not a process sandbox.

No user path is reopened after authorization. Keep policies alive until all
capabilities/streams close. Input authorization binds the current file, not a
previously approved content digest. No A1 integration or hash implementation.
"""
import ctypes as C
import os
import re
import stat
import threading
from dataclasses import dataclass, field
from typing import Literal

if os.name == "nt":
    from ctypes import wintypes as W


class PathPolicyError(ValueError):
    """Invalid host policy or capability lifecycle."""


class PathTraversalError(PathPolicyError):
    pass


class PathNotAllowedError(PathPolicyError):
    pass


class PathLinkError(PathPolicyError):
    pass


class PathTypeError(PathPolicyError):
    pass


class PathExistsError(PathPolicyError):
    pass


class PathAccessError(PathPolicyError):
    pass


class PathResourceError(PathPolicyError):
    pass


def _relative(value):
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise PathTraversalError("Expected a nonempty relative path (at most 4096 characters)")
    if any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>"|?*~' for c in value):
        raise PathTraversalError("Forbidden path character or Windows alias")
    parts = value.split("/")
    for part in parts:
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or len(part.encode("utf-16-le", errors="surrogatepass")) > 510
                or any(0xD800 <= ord(c) <= 0xDFFF for c in part)):
            raise PathTraversalError("Invalid path component")
        stem = part.split(".")[0].rstrip(" ").upper()
        if (stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or re.fullmatch(r"(?:COM|LPT)[0-9¹²³]", stem)):
            raise PathTraversalError("Windows reserved device name")
    return parts


if os.name == "nt":
    class _Unicode(C.Structure):
        _fields_ = [("Length", W.USHORT), ("MaximumLength", W.USHORT),
                    ("Buffer", W.LPWSTR)]


    class _Attributes(C.Structure):
        _fields_ = [("Length", W.ULONG), ("RootDirectory", W.HANDLE),
                    ("ObjectName", C.POINTER(_Unicode)), ("Attributes", W.ULONG),
                    ("SecurityDescriptor", C.c_void_p),
                    ("SecurityQualityOfService", C.c_void_p)]


    class _Status(C.Structure):
        _fields_ = [("Status", C.c_void_p), ("Information", C.c_size_t)]


    class _Info(C.Structure):
        _fields_ = [("attributes", W.DWORD), ("creation", W.FILETIME),
                    ("access", W.FILETIME), ("write", W.FILETIME),
                    ("volume", W.DWORD), ("size_high", W.DWORD),
                    ("size_low", W.DWORD), ("links", W.DWORD),
                    ("id_high", W.DWORD), ("id_low", W.DWORD)]


    class _FileId128(C.Structure):
        _fields_ = [("identifier", C.c_ubyte * 16)]


    class _FileIdInfo(C.Structure):
        _fields_ = [("volume_serial_number", C.c_ulonglong), ("file_id", _FileId128)]


if os.name == "nt":
    _k = C.WinDLL("kernel32", use_last_error=True)
    _nt = C.WinDLL("ntdll")
    _nt.NtCreateFile.argtypes = [
        C.POINTER(W.HANDLE), W.DWORD, C.POINTER(_Attributes),
        C.POINTER(_Status), C.c_void_p, W.DWORD, W.DWORD, W.DWORD,
        W.DWORD, C.c_void_p, W.DWORD]
    _nt.NtCreateFile.restype = C.c_long
    _nt.RtlNtStatusToDosError.argtypes = [C.c_long]
    _nt.RtlNtStatusToDosError.restype = W.ULONG
    _k.CloseHandle.argtypes = [W.HANDLE]
    _k.CloseHandle.restype = W.BOOL
    _k.GetFileInformationByHandle.argtypes = [W.HANDLE, C.POINTER(_Info)]
    _k.GetFileInformationByHandle.restype = W.BOOL
    _k.GetFileInformationByHandleEx.argtypes = [
        W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
    _k.GetFileInformationByHandleEx.restype = W.BOOL
    _k.GetFileType.argtypes = [W.HANDLE]
    _k.GetFileType.restype = W.DWORD
    _k.GetFinalPathNameByHandleW.argtypes = [W.HANDLE, W.LPWSTR, W.DWORD, W.DWORD]
    _k.GetFinalPathNameByHandleW.restype = W.DWORD
    _k.GetDriveTypeW.argtypes = [W.LPCWSTR]
    _k.GetDriveTypeW.restype = W.UINT
    _k.GetVolumeInformationByHandleW.argtypes = [
        W.HANDLE, W.LPWSTR, W.DWORD, C.POINTER(W.DWORD), C.POINTER(W.DWORD),
        C.POINTER(W.DWORD), W.LPWSTR, W.DWORD]
    _k.GetVolumeInformationByHandleW.restype = W.BOOL
    for _name in ("ReadFile", "WriteFile"):
        _fn = getattr(_k, _name)
        _fn.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
        _fn.restype = W.BOOL
    _k.FlushFileBuffers.argtypes = [W.HANDLE]
    _k.FlushFileBuffers.restype = W.BOOL


def _failure(code, operation):
    cause = C.WinError(code)
    category = PathExistsError if code in (80, 183) else PathAccessError
    raise category(f"{operation}: {cause}") from cause


class _Handle:
    def __init__(self, value):
        self.value = value

    def close(self):
        if self.value is not None:
            if os.name == "nt":
                _k.CloseHandle(self.value)
            else:
                os.close(self.value)
            self.value = None

    def __del__(self):
        self.close()


def _posix_inspect(handle, *, directory, expected=None, identity=None, limit=None):
    if handle.value is None:
        raise PathAccessError("Handle is closed")
    st = os.fstat(handle.value)
    if stat.S_ISLNK(st.st_mode):
        raise PathLinkError("Symlinks are forbidden")
    if bool(stat.S_ISDIR(st.st_mode)) != directory:
        raise PathTypeError("Unexpected file/directory type")
    if not directory:
        if not stat.S_ISREG(st.st_mode):
            raise PathTypeError("Only regular disk files are supported")
        if st.st_nlink != 1:
            raise PathLinkError("Hard-linked input/output files are forbidden")
    current_id = (st.st_dev, st.st_ino)
    if identity is not None and current_id != identity:
        raise PathAccessError("File identity changed")
    if limit is not None and st.st_size > limit:
        raise PathResourceError("File exceeds policy byte limit")
    return expected or "", current_id, st.st_size


def _posix_child(parent, name, directory, *, create=False, limit=None):
    flags = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    if directory:
        flags |= os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    elif create:
        flags |= os.O_WRONLY | os.O_CREAT | os.O_EXCL
    else:
        flags |= os.O_RDONLY
    try:
        fd = os.open(name, flags, 0o600, dir_fd=parent.value)
    except FileExistsError as exc:
        raise PathExistsError(f"open({name}): {exc}") from exc
    except OSError as exc:
        raise PathAccessError(f"open({name}): {exc}") from exc
    handle = _Handle(fd)
    try:
        details = _posix_inspect(handle, directory=directory, expected=name, limit=limit)
        return handle, details
    except BaseException:
        handle.close()
        raise


def _posix_root(path):
    value = os.fspath(path)
    if not isinstance(value, str) or not value.startswith("/") or "\x00" in value:
        raise PathPolicyError("Root must be an explicit absolute POSIX path")
    parts = [p for p in value.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise PathPolicyError("Root path cannot be filesystem root or contain relative components")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    handles = []
    identities = []
    try:
        root_fd = os.open("/", flags)
        handles.append(_Handle(root_fd))
        parent = handles[-1]
        for part in parts:
            parent, (_, identity, _) = _posix_child(parent, part, True)
            handles.append(parent)
            identities.append(identity)
        return handles, tuple(identities)
    except BaseException:
        for item in reversed(handles):
            item.close()
        raise


def _open(parent, name, *, create=False):
    # FILE_LIST_DIRECTORY on directories / FILE_READ_DATA on files is crucial:
    # metadata-only handles do NOT reliably enforce rename sharing restrictions.
    text = C.create_unicode_buffer(name)
    length = len(name.encode("utf-16-le"))
    u = _Unicode(length, length + 2, C.cast(text, W.LPWSTR))
    attrs = _Attributes(C.sizeof(_Attributes), parent, C.pointer(u), 0, None, None)
    handle, status = W.HANDLE(), _Status()
    # SYNCHRONIZE | READ_ATTRIBUTES | (WRITE_DATA or READ_DATA).
    access = 0x100080 | (2 if create else 1)
    # Single-component relative lookup, open reparse object itself, synchronous.
    # No FILE_DIRECTORY_FILE assumption: inspect the opened object instead.
    result = _nt.NtCreateFile(C.byref(handle), access, C.byref(attrs),
                             C.byref(status), None, 0x80,
                             0 if create else 1, 2 if create else 1,
                             0x200020, None, 0)
    if result < 0:
        _failure(_nt.RtlNtStatusToDosError(result), "NtCreateFile")
    return _Handle(handle.value)


def _inspect(handle, *, directory, expected=None, identity=None, limit=None):
    if handle.value is None:
        raise PathAccessError("Handle is closed")
    if _k.GetFileType(handle.value) != 1:
        raise PathTypeError("Only disk files/directories are supported")
    info = _Info()
    if not _k.GetFileInformationByHandle(handle.value, C.byref(info)):
        _failure(C.get_last_error(), "GetFileInformationByHandle")
    if info.attributes & 0x400:
        raise PathLinkError("All reparse points are forbidden")
    if bool(info.attributes & 0x10) != directory:
        raise PathTypeError("Unexpected file/directory type")
    if not directory and info.links != 1:
        raise PathLinkError("Hard-linked input/output files are forbidden")
    buf = C.create_unicode_buffer(32768)
    count = _k.GetFinalPathNameByHandleW(handle.value, buf, len(buf), 1)
    if not count:
        _failure(C.get_last_error(), "GetFinalPathNameByHandleW")
    if count >= len(buf):
        raise PathResourceError("Final path exceeds inspection buffer")
    actual = buf.value.rstrip("\\")
    if expected is not None and actual != expected:
        raise PathAccessError("Opened name differs from authorized canonical name")
    current_id = (info.volume, info.id_high, info.id_low)
    if identity is not None and current_id != identity:
        raise PathAccessError("File identity changed")
    size = (info.size_high << 32) | info.size_low
    if limit is not None and size > limit:
        raise PathResourceError("File exceeds policy byte limit")
    return actual, current_id, size


def _child(parent, name, directory, *, create=False, limit=None):
    parent_name, _, _ = _inspect(parent, directory=True)
    handle = _open(parent.value, name, create=create)
    try:
        details = _inspect(handle, directory=directory,
                           expected=parent_name + "\\" + name, limit=limit)
        return handle, details
    except BaseException:
        handle.close()
        raise


def _root(path):
    value = os.fspath(path)
    if not isinstance(value, str) or not re.match(r"^[A-Za-z]:\\", value):
        raise PathPolicyError("Root must be an explicit local drive-absolute path")
    rest = value[3:]
    if not rest or rest.endswith("\\") or "/" in rest:
        raise PathPolicyError("Drive root, trailing separators and slash aliases are forbidden")
    parts = _relative(rest.replace("\\", "/"))
    drive = value[:3]
    if _k.GetDriveTypeW(drive) != 3:
        raise PathPolicyError("Only fixed local drives are supported")
    handles = []
    try:
        handle = _open(None, "\\??\\" + drive)
        handles.append(handle)
        final, _, _ = _inspect(handle, directory=True)
        if not re.fullmatch(r"\\\\\?\\Volume\{[0-9a-fA-F-]+\}", final):
            raise PathPolicyError("Drive aliases/SUBST roots are unsupported")
        fs = C.create_unicode_buffer(64)
        if not _k.GetVolumeInformationByHandleW(
                handle.value, None, 0, None, None, None, fs, len(fs)):
            _failure(C.get_last_error(), "GetVolumeInformationByHandleW")
        if fs.value != "NTFS":
            raise PathPolicyError("Only NTFS has been selected for this implementation")
        identities = []
        for part in parts:
            handle, (_, identity, _) = _child(handle, part, True)
            handles.append(handle)
            identities.append(identity)
        return handles, tuple(identities)
    except BaseException:
        for item in reversed(handles):
            item.close()
        raise


@dataclass(frozen=True)
class PathPolicy:
    """Construct ONLY from trusted host configuration, never request/model data.

    Roots and all ancestors remain pinned. No reload, automatic allowlisting,
    directory creation or content-baseline recalculation is provided.
    """
    input_root: object
    output_root: object
    allowed_inputs: frozenset
    max_input_bytes: int
    max_output_bytes: int
    _lock: object = field(default_factory=threading.RLock, init=False, repr=False)
    _state: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def __post_init__(self):
        for limit in (self.max_input_bytes, self.max_output_bytes):
            if type(limit) is not int or limit < 0:
                raise PathPolicyError("Byte limits must be nonnegative integers")
        if not isinstance(self.allowed_inputs, (set, frozenset, list, tuple)):
            raise PathPolicyError("Provide an explicit collection of relative file names")
        allowed = frozenset(self.allowed_inputs)
        for name in allowed:
            _relative(name)
        object.__setattr__(self, "allowed_inputs", allowed)
        root_fn = _root if os.name == "nt" else _posix_root
        inputs, input_ids = root_fn(self.input_root)
        outputs = []
        try:
            outputs, output_ids = root_fn(self.output_root)
            if input_ids[-1] in output_ids or output_ids[-1] in input_ids:
                raise PathPolicyError("Input/output roots must be disjoint, not nested")
            self._state.update(inputs=inputs, outputs=outputs, active=0, closed=False)
        except BaseException:
            for handle in reversed(inputs + outputs):
                handle.close()
            raise

    def close(self):
        with self._lock:
            if self._state.get("closed", True):
                return
            if self._state["active"]:
                raise PathPolicyError("Close all capabilities/streams before the policy")
            for handle in reversed(self._state["inputs"] + self._state["outputs"]):
                handle.close()
            self._state["closed"] = True

    def __enter__(self):
        _live(self)
        return self

    def __exit__(self, *args):
        self.close()


def _live(policy):
    if not isinstance(policy, PathPolicy) or policy._state.get("closed", True):
        raise PathPolicyError("An open host-created PathPolicy is required")


_KEY = object()


class _Authorized:
    def __init__(self, key, policy, handles, name, mode, details):
        if key is not _KEY:
            raise PathPolicyError("Capabilities must come from authorize functions")
        self._policy, self._handles = policy, handles
        self._name, self._mode, self._details = name, mode, details
        self._closed, self._used = False, False
        policy._state["active"] += 1

    def close(self):
        with self._policy._lock:
            if not self._closed:
                for handle in reversed(self._handles):
                    handle.close()
                self._closed = True
                self._policy._state["active"] -= 1

    def __enter__(self):
        if self._closed:
            raise PathAccessError("Capability is closed")
        return self

    def __exit__(self, *args):
        self.close()

    def __del__(self):
        if hasattr(self, "_closed"):
            self.close()


def _authorize(policy, relative_path, mode):
    parts = _relative(relative_path)
    with policy._lock:
        _live(policy)
        if mode == "r" and relative_path not in policy.allowed_inputs:
            raise PathNotAllowedError("File is not in the exact input allowlist")
        parent = policy._state["inputs" if mode == "r" else "outputs"][-1]
        handles = []
        child_fn = _child if os.name == "nt" else _posix_child
        try:
            for part in parts[:-1]:
                parent, _ = child_fn(parent, part, True)
                handles.append(parent)
            details = None
            if mode == "r":
                handle, details = child_fn(parent, parts[-1], False,
                                           limit=policy.max_input_bytes)
                handles.append(handle)
            return _Authorized(_KEY, policy, handles, parts[-1], mode, details)
        except BaseException:
            for handle in reversed(handles):
                handle.close()
            raise


def authorize_input(policy, relative_path):
    """Open and pin the allowlisted file immediately; caller must close the token."""
    return _authorize(policy, relative_path, "r")


def authorize_output(policy, relative_path):
    """Pin existing parents; target is tested atomically by create_output."""
    return _authorize(policy, relative_path, "w")


def _consume(token, mode):
    if not isinstance(token, _Authorized):
        raise PathPolicyError("Expected an authorization capability")
    with token._policy._lock:
        _live(token._policy)
        if token._closed or token._used or token._mode != mode:
            raise PathAccessError("Closed, consumed or wrong-direction capability")
        if mode == "w":
            parent = (token._handles[-1] if token._handles
                      else token._policy._state["outputs"][-1])
            child_fn = _child if os.name == "nt" else _posix_child
            handle, details = child_fn(parent, token._name, False, create=True,
                                       limit=token._policy.max_output_bytes)
            token._handles.append(handle)
            token._details = details
        token._used = True
        return _Stream(token)


def open_input(authorized_input):
    return _consume(authorized_input, "r")


def create_output(authorized_output):
    return _consume(authorized_output, "w")


class _Stream:
    """Sequential binary stream without raw handles, seek or arbitrary reopen.

    This is an API boundary, not a defence against hostile Python introspection.
    Partial output is retained on I/O failure; publication/cleanup is host-owned.
    """
    def __init__(self, token):
        self._token, self._count = token, 0

    @property
    def closed(self):
        return self._token._closed

    def _checked(self, mode):
        t = self._token
        if t._closed or t._mode != mode:
            raise PathAccessError("Closed stream or operation forbidden by access mode")
        limit = (t._policy.max_input_bytes if mode == "r"
                 else t._policy.max_output_bytes)
        inspect_fn = _inspect if os.name == "nt" else _posix_inspect
        inspect_fn(t._handles[-1], directory=False, expected=t._details[0],
                   identity=t._details[1], limit=limit)
        return t._handles[-1].value, limit

    def read(self, size=-1):
        with self._token._policy._lock:
            handle, limit = self._checked("r")
            if type(size) is not int or size < -1:
                raise PathResourceError("Invalid read size")
            remaining = limit - self._count
            wanted = remaining + 1 if size == -1 else min(size, remaining + 1)
            chunks = []
            while wanted:
                amount = min(wanted, 65536)
                if os.name == "nt":
                    buf, count = C.create_string_buffer(amount), W.DWORD()
                    if not _k.ReadFile(handle, buf, amount, C.byref(count), None):
                        _failure(C.get_last_error(), "ReadFile")
                    chunk = buf.raw[:count.value]
                else:
                    chunk = os.read(handle, amount)
                self._count += len(chunk)
                if self._count > limit:
                    raise PathResourceError("Input byte budget exceeded")
                if not chunk:
                    break
                chunks.append(chunk)
                wanted -= len(chunk)
            return b"".join(chunks)

    def write(self, data):
        with self._token._policy._lock:
            handle, limit = self._checked("w")
            if not isinstance(data, bytes):
                raise PathTypeError("write requires bytes")
            if len(data) > limit - self._count:
                raise PathResourceError("Output byte budget exceeded")
            offset = 0
            while offset < len(data):
                chunk = data[offset:offset + 65536]
                if os.name == "nt":
                    buf, count = C.create_string_buffer(chunk), W.DWORD()
                    if not _k.WriteFile(handle, buf, len(chunk), C.byref(count), None):
                        _failure(C.get_last_error(), "WriteFile")
                    written = count.value
                else:
                    written = os.write(handle, chunk)
                if not written:
                    raise PathAccessError("WriteFile made no progress")
                offset += written
                self._count += written
            return offset

    def flush(self):
        with self._token._policy._lock:
            handle, _ = self._checked("w")
            if os.name == "nt":
                if not _k.FlushFileBuffers(handle):
                    _failure(C.get_last_error(), "FlushFileBuffers")
            else:
                os.fsync(handle)

    def close(self):
        with self._token._policy._lock:
            if self.closed:
                return
            try:
                if self._token._mode == "w":
                    self.flush()
            finally:
                self._token.close()

    def __enter__(self):
        if self.closed:
            raise PathAccessError("Stream is closed")
        return self

    def __exit__(self, *args):
        self.close()

    def __del__(self):
        # Best-effort release only; use explicit/context close for flush errors.
        if hasattr(self, "_token"):
            self._token.close()


@dataclass(frozen=True, slots=True)
class ImmutableInputIdentity:
    """Observed metadata only, never a capability or an atomic content snapshot."""
    volume_serial_number: int
    file_id: bytes
    size_bytes: int
    file_type: Literal["regular_file"]
    attributes: int
    link_count: int
    last_write_time_100ns: int


def describe_authorized_input(token) -> ImmutableInputIdentity:
    """Describe the held input handle, including while its consumed stream lives.

    Unlike read(), this new operation also rejects a size change from authorization.
    It does not consume the token, move the file position or update any baseline.
    """
    if not isinstance(token, _Authorized):
        raise PathPolicyError("Expected an authorization capability")
    with token._policy._lock:
        _live(token._policy)
        if token._closed or token._mode != "r":
            raise PathAccessError("Closed or wrong-direction capability")
        handle = token._handles[-1]
        expected, identity, authorized_size = token._details
        limit = token._policy.max_input_bytes
        before = _inspect(handle, directory=False, expected=expected,
                          identity=identity, limit=limit)
        if before[2] != authorized_size:
            raise PathAccessError("File size changed since authorization")

        info = _Info()
        if not _k.GetFileInformationByHandle(handle.value, C.byref(info)):
            _failure(C.get_last_error(), "GetFileInformationByHandle")
        if info.attributes & 0x400:
            raise PathLinkError("All reparse points are forbidden")
        if info.attributes & 0x10:
            raise PathTypeError("Expected a regular file")
        if info.links != 1:
            raise PathLinkError("Hard-linked input files are forbidden")
        if (info.volume, info.id_high, info.id_low) != identity:
            raise PathAccessError("File identity changed")
        size = (info.size_high << 32) | info.size_low
        if size > limit:
            raise PathResourceError("File exceeds policy byte limit")
        if size != authorized_size:
            raise PathAccessError("File size changed since authorization")

        extended = _FileIdInfo()
        if not _k.GetFileInformationByHandleEx(
                handle.value, 18, C.byref(extended), C.sizeof(extended)):
            _failure(C.get_last_error(), "GetFileInformationByHandleEx(FileIdInfo)")
        after = _inspect(handle, directory=False, expected=expected,
                         identity=identity, limit=limit)
        if after[2] != authorized_size:
            raise PathAccessError("File size changed during identity query")
        return ImmutableInputIdentity(
            volume_serial_number=int(extended.volume_serial_number),
            file_id=bytes(extended.file_id.identifier),
            size_bytes=size,
            file_type="regular_file",
            attributes=int(info.attributes),
            link_count=int(info.links),
            last_write_time_100ns=(info.write.dwHighDateTime << 32) | info.write.dwLowDateTime,
        )

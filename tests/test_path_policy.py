"""A2-1 synthetic Windows filesystem tests; never open competition data."""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.security import path_policy as p

pytestmark = pytest.mark.skipif(os.name != "nt", reason="UNVERIFIED: real Windows required")


@pytest.fixture
def roots(tmp_path):
    incoming, outgoing = tmp_path / "input", tmp_path / "output"
    incoming.mkdir()
    outgoing.mkdir()
    (incoming / "sub").mkdir()
    (outgoing / "sub").mkdir()
    (incoming / "sub" / "data.txt").write_bytes(b"hello")
    return incoming, outgoing


def policy(roots, **kwargs):
    args = dict(input_root=roots[0], output_root=roots[1],
                allowed_inputs={"sub/data.txt"}, max_input_bytes=10, max_output_bytes=10)
    args.update(kwargs)
    return p.PathPolicy(**args)


def test_read_and_read_only(roots):
    with policy(roots) as rules:
        with p.open_input(p.authorize_input(rules, "sub/data.txt")) as stream:
            assert stream.read(2) == b"he"
            assert stream.read() == b"llo"
            assert stream.read() == b""
            with pytest.raises(p.PathAccessError):
                stream.write(b"x")
            assert not hasattr(stream, "fileno")


def test_output_and_write_only(roots):
    with policy(roots) as rules:
        with p.create_output(p.authorize_output(rules, "sub/new.txt")) as stream:
            assert stream.write(b"hello") == 5
            stream.flush()
            with pytest.raises(p.PathAccessError):
                stream.read()
    assert (roots[1] / "sub/new.txt").read_bytes() == b"hello"


@pytest.mark.parametrize("name", [
    "../x", "..\\x", "sub/../x", "C:\\x", "C:x", "\\\\server\\share\\x",
    "\\\\?\\C:\\x", "\\\\.\\NUL", "/x", "file:stream", "file.",
    "file ", "sub./x", "sub /x", "CON", "nul.txt", "COM1.log", "LPT9",
    "COM¹.txt", "CONOUT$", "sub//x", "sub\\x", "./x", "sub/./x", "sub/",
    "", "x\x00y", "x\ny", "x?y", "x*y", "LONGNA~1", "x\ud800",
])
def test_path_attacks(roots, name):
    with policy(roots) as rules:
        for authorize in (p.authorize_input, p.authorize_output):
            with pytest.raises(p.PathTraversalError):
                authorize(rules, name)


def test_allowlist_and_no_autoreload(roots):
    names = ["sub/data.txt"]
    with policy(roots, allowed_inputs=names) as rules:
        names.append("other.txt")
        with pytest.raises(p.PathNotAllowedError):
            p.authorize_input(rules, "other.txt")
        with pytest.raises(p.PathNotAllowedError):
            p.authorize_input(rules, "sub/DATA.txt")
        with pytest.raises(AttributeError):
            rules.input_root = roots[1]


@pytest.mark.parametrize("change", ["same", "output_inside", "input_inside"])
def test_roots_disjoint(roots, change):
    i, o = roots
    if change == "same":
        o = i
    elif change == "output_inside":
        o = i / "sub"
    else:
        i = o / "sub"
    with pytest.raises(p.PathPolicyError):
        policy((i, o))


@pytest.mark.parametrize("bad", ["C:relative", "\\\\server\\share", "\\\\?\\C:\\x", "relative"])
def test_untrusted_root_forms(roots, bad):
    with pytest.raises(p.PathPolicyError):
        policy(roots, input_root=bad)


def test_invalid_limit(roots):
    with pytest.raises(p.PathPolicyError):
        policy(roots, max_input_bytes=True)


def test_input_over_limit(roots):
    with policy(roots, max_input_bytes=4) as rules:
        with pytest.raises(p.PathResourceError):
            p.authorize_input(rules, "sub/data.txt")


def test_output_budget_and_nonbytes(roots):
    with policy(roots, max_output_bytes=5) as rules:
        with p.create_output(p.authorize_output(rules, "new")) as stream:
            with pytest.raises(p.PathTypeError):
                stream.write("text")
            stream.write(b"123")
            with pytest.raises(p.PathResourceError):
                stream.write(b"456")
            stream.write(b"45")
            with pytest.raises(p.PathResourceError):
                stream.write(b"6")
    assert (roots[1] / "new").read_bytes() == b"12345"


def test_existing_output(roots):
    (roots[1] / "old").write_bytes(b"baseline")
    with policy(roots) as rules:
        with p.authorize_output(rules, "old") as token:
            with pytest.raises(p.PathExistsError) as error:
                p.create_output(token)
            assert isinstance(error.value.__cause__, OSError)
    assert (roots[1] / "old").read_bytes() == b"baseline"


def test_concurrent_exclusive_creation(roots):
    barrier = threading.Barrier(8)
    def worker(_):
        # Independent policies/locks: success depends on NT FILE_CREATE,
        # not serialization by one shared Python lock.
        with policy(roots) as rules:
            with p.authorize_output(rules, "race") as token:
                barrier.wait(timeout=15)
                try:
                    with p.create_output(token) as stream:
                        stream.write(b"winner")
                    return True
                except (p.PathExistsError, p.PathAccessError):
                    return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(worker, range(8))) == 1
    assert (roots[1] / "race").read_bytes() == b"winner"


def test_target_and_parent_pinned_after_authorization(roots):
    i, o = roots
    with policy(roots) as rules:
        with p.authorize_input(rules, "sub/data.txt") as token:
            for source in (i / "sub/data.txt", i / "sub", i):
                with pytest.raises(OSError) as error:
                    source.rename(source.with_name(source.name + "-moved"))
                assert error.value.winerror in (5, 32)
            with pytest.raises(OSError):
                (i / "sub/data.txt").write_bytes(b"attack")
            with p.open_input(token) as stream:
                assert stream.read() == b"hello"
        with p.authorize_output(rules, "sub/result") as token:
            with pytest.raises(OSError):
                (o / "sub").rename(o / "moved")
            with p.create_output(token) as stream:
                stream.write(b"safe")


def test_parent_replacement_during_traversal(roots, monkeypatch):
    original = p._open
    attacked = []
    with policy(roots) as rules:
        def racing_open(parent, name, **kwargs):
            if name == "data.txt":
                def attack():
                    with pytest.raises(OSError) as error:
                        (roots[0] / "sub").rename(roots[0] / "moved")
                    return error.value.winerror
                with ThreadPoolExecutor(max_workers=1) as pool:
                    attacked.append(pool.submit(attack).result())
            return original(parent, name, **kwargs)
        monkeypatch.setattr(p, "_open", racing_open)
        with p.open_input(p.authorize_input(rules, "sub/data.txt")) as stream:
            assert stream.read() == b"hello"
    assert len(attacked) == 1 and attacked[0] in (5, 32)


def test_existing_delete_handle_fails_closed(roots):
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
    k.CreateFileW.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    h = k.CreateFileW(str(roots[0] / "sub"), 0x10000, 7, None, 3, 0x02200000, None)
    assert h != C.c_void_p(-1).value
    try:
        with policy(roots) as rules:
            with pytest.raises(p.PathAccessError) as error:
                p.authorize_input(rules, "sub/data.txt")
            assert error.value.__cause__.winerror == 32
    finally:
        k.CloseHandle(h)


def test_directory_instead_of_file(roots):
    with policy(roots, allowed_inputs={"sub"}) as rules:
        with pytest.raises(p.PathTypeError):
            p.authorize_input(rules, "sub")


def test_no_automatic_parent_creation(roots):
    with policy(roots) as rules:
        with pytest.raises(p.PathAccessError):
            p.authorize_output(rules, "missing/new")


def test_identity_and_final_path_checks(roots):
    with policy(roots) as rules:
        with p.authorize_input(rules, "sub/data.txt") as token:
            handle = token._handles[-1]
            with pytest.raises(p.PathAccessError):
                p._inspect(handle, directory=False, identity=(0, 0, 0))
            with pytest.raises(p.PathAccessError):
                p._inspect(handle, directory=False, expected="wrong")


def test_capability_lifecycle(roots):
    rules = policy(roots)
    token = p.authorize_input(rules, "sub/data.txt")
    try:
        with pytest.raises(p.PathPolicyError):
            rules.close()
        with p.open_input(token) as stream:
            with pytest.raises(p.PathAccessError):
                p.open_input(token)
        with pytest.raises(p.PathAccessError):
            stream.read()
    finally:
        token.close()
        rules.close()
    with pytest.raises(p.PathPolicyError):
        p.authorize_input(rules, "sub/data.txt")


def _junction(path, target):
    path.mkdir()
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
    k.CreateFileW.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, C.c_void_p, W.DWORD,
                                  C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
    h = k.CreateFileW(str(path), 0x40000000, 7, None, 3, 0x02200000, None)
    if h == C.c_void_p(-1).value:
        raise C.WinError(C.get_last_error())
    try:
        substitute = ("\\??\\" + str(target)).encode("utf-16-le")
        display = str(target).encode("utf-16-le")
        data = substitute + b"\0\0" + display + b"\0\0"
        raw = struct.pack("<IHHHHHH", 0xA0000003, 8 + len(data), 0,
                          0, len(substitute), len(substitute) + 2, len(display)) + data
        buf, count = C.create_string_buffer(raw), W.DWORD()
        if not k.DeviceIoControl(h, 0x900A4, buf, len(raw), None, 0, C.byref(count), None):
            raise C.WinError(C.get_last_error())
    finally:
        k.CloseHandle(h)


@pytest.mark.parametrize("location", ["input", "output", "root"])
def test_junction_outside_root(roots, tmp_path, location):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "data.txt").write_bytes(b"outside")
    link = (roots[1] if location == "output" else roots[0]) / "link"
    _junction(link, outside)
    try:
        if location == "root":
            with pytest.raises(p.PathLinkError):
                policy(roots, input_root=link)
        else:
            with policy(roots, allowed_inputs={"link/data.txt"}) as rules:
                with pytest.raises(p.PathLinkError):
                    if location == "input":
                        p.authorize_input(rules, "link/data.txt")
                    else:
                        p.authorize_output(rules, "link/new")
        assert not (outside / "new").exists()
    finally:
        os.rmdir(link)  # unlink this test junction only, never recurse through it


def test_symlink_outside_root(roots, tmp_path):
    target = tmp_path / "outside.txt"
    target.write_bytes(b"outside")
    link = roots[0] / "linked"
    try:
        os.symlink(target, link)
    except OSError as error:
        if error.winerror == 1314:
            pytest.skip("UNVERIFIED: SeCreateSymbolicLinkPrivilege unavailable (1314)")
        raise
    try:
        with policy(roots, allowed_inputs={"linked"}) as rules:
            with pytest.raises(p.PathLinkError):
                p.authorize_input(rules, "linked")
    finally:
        link.unlink()


def test_other_reparse_tag():
    pytest.skip("UNVERIFIED: no independently provisioned non-junction/non-symlink reparse fixture")


def test_hardlink_rejected(roots, tmp_path):
    target = tmp_path / "outside.txt"
    target.write_bytes(b"outside")
    os.link(target, roots[0] / "linked")
    with policy(roots, allowed_inputs={"linked"}) as rules:
        with pytest.raises(p.PathLinkError):
            p.authorize_input(rules, "linked")


def test_non_disk_handle_rejected():
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreatePipe.argtypes = [C.POINTER(W.HANDLE), C.POINTER(W.HANDLE), C.c_void_p, W.DWORD]
    k.CreatePipe.restype = W.BOOL
    read, write = W.HANDLE(), W.HANDLE()
    assert k.CreatePipe(C.byref(read), C.byref(write), None, 0)
    a, b = p._Handle(read.value), p._Handle(write.value)
    try:
        with pytest.raises(p.PathTypeError):
            p._inspect(a, directory=False)
    finally:
        a.close()
        b.close()


def test_directory_permission_denied(roots):
    creation = subprocess.CREATE_NO_WINDOW
    user = subprocess.check_output(["whoami"], text=True, creationflags=creation).strip()
    directory = roots[0] / "sub"
    result = subprocess.run(["icacls", str(directory), "/deny", user + ":(RD)"],
                            capture_output=True, text=True, creationflags=creation)
    if result.returncode:
        pytest.skip("UNVERIFIED: unable to set temporary test directory ACL: " + result.stdout)
    try:
        with policy(roots) as rules:
            with pytest.raises(p.PathAccessError) as error:
                p.authorize_input(rules, "sub/data.txt")
            assert error.value.__cause__.winerror == 5
    finally:
        restored = subprocess.run(["icacls", str(directory), "/remove:d", user],
                                  capture_output=True, text=True, creationflags=creation)
        assert restored.returncode == 0, restored.stdout + restored.stderr


def test_output_target_appears_after_authorization(roots):
    with policy(roots) as rules:
        with p.authorize_output(rules, "late") as token:
            (roots[1] / "late").write_bytes(b"existing")
            with pytest.raises(p.PathExistsError):
                p.create_output(token)
    assert (roots[1] / "late").read_bytes() == b"existing"


def test_input_open_does_not_reopen_path(roots, monkeypatch):
    with policy(roots) as rules:
        with p.authorize_input(rules, "sub/data.txt") as token:
            def forbidden(*args, **kwargs):
                pytest.fail("open_input must reuse the pinned authorized handle")
            monkeypatch.setattr(p, "_open", forbidden)
            with p.open_input(token) as stream:
                assert stream.read() == b"hello"


def test_existing_writer_rejected(roots):
    with (roots[0] / "sub/data.txt").open("r+b") as writer:
        with policy(roots) as rules:
            with pytest.raises(p.PathAccessError) as error:
                p.authorize_input(rules, "sub/data.txt")
            assert error.value.__cause__.winerror == 32


def test_root_replacement_denied_through_stream_lifetime(roots):
    with policy(roots) as rules:
        with p.create_output(p.authorize_output(rules, "new")) as stream:
            with pytest.raises(OSError):
                roots[1].rename(roots[1].with_name("moved"))
            with pytest.raises(p.PathPolicyError):
                rules.close()
            stream.write(b"safe")


def test_zero_byte_limits(roots):
    (roots[0] / "empty").write_bytes(b"")
    with policy(roots, allowed_inputs={"empty"}, max_input_bytes=0,
                max_output_bytes=0) as rules:
        with p.open_input(p.authorize_input(rules, "empty")) as stream:
            assert stream.read() == b""
        with p.create_output(p.authorize_output(rules, "empty")) as stream:
            assert stream.write(b"") == 0
            with pytest.raises(p.PathResourceError):
                stream.write(b"x")


def test_pinned_directory_reparse_mutation_handle_denied(roots):
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p,
                              W.DWORD, W.DWORD, W.HANDLE]
    k.CreateFileW.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    with policy(roots) as rules:
        with p.authorize_output(rules, "sub/new"):
            h = k.CreateFileW(str(roots[1] / "sub"), 0x40000000, 7,
                              None, 3, 0x02200000, None)
            if h != C.c_void_p(-1).value:
                k.CloseHandle(h)
                pytest.fail("Write handle capable of reparse mutation was granted")
            assert C.get_last_error() == 32


def test_junction_mutation_between_check_and_create(roots, tmp_path, monkeypatch):
    # Sharing flags do not stop FILE_WRITE_ATTRIBUTES. Inject a real junction
    # AFTER _child inspects the parent and BEFORE its relative NtCreateFile.
    # The native call must fail closed without creating anything outside.
    parent = roots[1] / "sub"
    outside = tmp_path / "outside-race"
    outside.mkdir()
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p,
                              W.DWORD, W.DWORD, W.HANDLE]
    k.CreateFileW.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, C.c_void_p, W.DWORD,
                                  C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
    k.DeviceIoControl.restype = W.BOOL
    h = k.CreateFileW(str(parent), 0x100, 7, None, 3, 0x02200000, None)
    assert h != C.c_void_p(-1).value
    changed = False
    original = p._open
    substitute = ("\\??\\" + str(outside)).encode("utf-16-le")
    display = str(outside).encode("utf-16-le")
    data = substitute + b"\0\0" + display + b"\0\0"
    raw = struct.pack("<IHHHHHH", 0xA0000003, 8 + len(data), 0,
                      0, len(substitute), len(substitute) + 2, len(display)) + data
    count = W.DWORD()
    try:
        with policy(roots) as rules:
            with p.authorize_output(rules, "sub/race-output") as token:
                def race(parent_handle, name, **kwargs):
                    nonlocal changed
                    buf = C.create_string_buffer(raw)
                    assert k.DeviceIoControl(h, 0x900A4, buf, len(raw), None, 0,
                                              C.byref(count), None)
                    changed = True
                    return original(parent_handle, name, **kwargs)
                monkeypatch.setattr(p, "_open", race)
                try:
                    with pytest.raises(p.PathAccessError) as error:
                        p.create_output(token)
                    assert error.value.__cause__.winerror == 1921
                    assert not (outside / "race-output").exists()
                finally:
                    monkeypatch.setattr(p, "_open", original)
                    if changed:
                        undo = struct.pack("<IHH", 0xA0000003, 0, 0)
                        buf = C.create_string_buffer(undo)
                        assert k.DeviceIoControl(h, 0x900AC, buf, len(undo), None,
                                                  0, C.byref(count), None)
                    assert not (parent / "race-output").exists()
    finally:
        k.CloseHandle(h)


def test_unicode_path_and_payload(roots):
    name = "中文资料.json"
    payload = "证据".encode("utf-8")
    (roots[0] / name).write_bytes(payload)
    with policy(roots, allowed_inputs={name}) as rules:
        with p.open_input(p.authorize_input(rules, name)) as source:
            assert source.read() == payload
        with p.create_output(p.authorize_output(rules, "结果.json")) as destination:
            destination.write(payload)
    assert (roots[1] / "结果.json").read_bytes() == payload

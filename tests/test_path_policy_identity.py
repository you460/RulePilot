"""A2-1.1: real Windows metadata/lifecycle tests and explicitly injected failures."""
import builtins
import ctypes as C
from ctypes import wintypes as W
from dataclasses import FrozenInstanceError, fields
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.security import path_policy as p

pytestmark = pytest.mark.skipif(os.name != "nt", reason="UNVERIFIED: real Windows required")


@pytest.fixture
def rules(tmp_path):
    incoming, outgoing = tmp_path / "input", tmp_path / "output"
    incoming.mkdir()
    outgoing.mkdir()
    (incoming / "data.txt").write_bytes(b"hello")
    with p.PathPolicy(incoming, outgoing, {"data.txt"}, 10, 10) as policy:
        yield policy


def state(token):
    return (token._used, token._closed, token._policy._state["active"],
            token._details, tuple(h.value for h in token._handles))


def inject_info(monkeypatch, mutation, at):
    """Alter one native metadata reply, not the real file or the authorization."""
    original = p._k.GetFileInformationByHandle
    calls = []

    def query(handle, result):
        ok = original(handle, result)
        calls.append(handle)
        if ok and len(calls) == at:
            mutation(C.cast(result, C.POINTER(p._Info)).contents)
        return ok

    monkeypatch.setattr(p._k, "GetFileInformationByHandle", query)
    return calls


def test_unconsumed_native_identity_and_open_once(rules):
    with p.authorize_input(rules, "data.txt") as token:
        baseline = state(token)
        result = p.describe_authorized_input(token)
        assert state(token) == baseline
        assert result.size_bytes == 5
        assert result.file_type == "regular_file"
        assert result.link_count == 1
        assert not result.attributes & (0x400 | 0x10)
        assert type(result.volume_serial_number) is int
        assert type(result.file_id) is bytes and len(result.file_id) == 16
        assert type(result.last_write_time_100ns) is int
        assert result.last_write_time_100ns > 0
        # Independently repeat the real FileIdInfo query on the same held handle.
        native = p._FileIdInfo()
        assert p._k.GetFileInformationByHandleEx(
            token._handles[-1].value, 18, C.byref(native), C.sizeof(native))
        assert result.volume_serial_number == native.volume_serial_number
        assert result.file_id == bytes(native.file_id.identifier)
        with p.open_input(token) as stream:
            assert stream.read() == b"hello"
            with pytest.raises(p.PathAccessError):
                p.open_input(token)


def test_consumed_token_eof_position_and_repeated_queries(rules):
    with p.authorize_input(rules, "data.txt") as token:
        with p.open_input(token) as stream:
            assert stream.read(2) == b"he"
            baseline, count = state(token), stream._count
            identities = [p.describe_authorized_input(token) for _ in range(3)]
            assert identities[0] == identities[1] == identities[2]
            assert state(token) == baseline
            assert stream._count == count
            with pytest.raises(p.PathPolicyError):
                rules.close()
            with pytest.raises(p.PathAccessError):
                p.open_input(token)
            assert stream.read() == b"llo"
            assert stream.read() == b""
            assert p.describe_authorized_input(token) == identities[0]
        assert rules._state["active"] == 0
        with pytest.raises(p.PathAccessError):
            p.describe_authorized_input(token)


@pytest.mark.parametrize("closer", ["token", "stream"])
def test_closed_capability_rejected(rules, closer):
    token = p.authorize_input(rules, "data.txt")
    stream = p.open_input(token)
    try:
        (token if closer == "token" else stream).close()
        assert stream.closed
        assert rules._state["active"] == 0
        with pytest.raises(p.PathAccessError):
            p.describe_authorized_input(token)
        with pytest.raises(p.PathAccessError):
            stream.read()
    finally:
        stream.close()
        token.close()


def test_closed_policy_check_order(rules):
    token = p.authorize_input(rules, "data.txt")
    token.close()
    rules.close()
    with pytest.raises(p.PathPolicyError):
        p.describe_authorized_input(token)


@pytest.mark.parametrize("bad", [None, "data.txt", {}, [], 123, object()])
def test_invalid_parameter_rejected(bad):
    with pytest.raises(p.PathPolicyError):
        p.describe_authorized_input(bad)


def test_stream_is_not_token_and_allowlist_still_required(rules):
    with pytest.raises(p.PathNotAllowedError):
        p.authorize_input(rules, "other.txt")
    with p.open_input(p.authorize_input(rules, "data.txt")) as stream:
        with pytest.raises(p.PathPolicyError):
            p.describe_authorized_input(stream)


@pytest.mark.parametrize("consumed", [False, True])
def test_output_capability_rejected(rules, consumed):
    with p.authorize_output(rules, "new.txt") as token:
        stream = p.create_output(token) if consumed else None
        try:
            baseline = state(token)
            with pytest.raises(p.PathAccessError):
                p.describe_authorized_input(token)
            assert state(token) == baseline
        finally:
            if stream:
                stream.close()


def test_descriptor_is_detached_and_immutable(rules):
    with p.authorize_input(rules, "data.txt") as token:
        result = p.describe_authorized_input(token)
        assert {f.name for f in fields(result)} == {
            "volume_serial_number", "file_id", "size_bytes", "file_type",
            "attributes", "link_count", "last_write_time_100ns"}
        assert not hasattr(result, "__dict__")
        assert all(type(getattr(result, f.name)) in (int, bytes, str) for f in fields(result))
        with pytest.raises(FrozenInstanceError):
            result.size_bytes = 0
        with pytest.raises(FrozenInstanceError):
            del result.file_id
        with pytest.raises(TypeError):
            result.file_id[0] = 0
    assert result.size_bytes == 5  # A detached value, not an active capability.
    assert rules._state["active"] == 0


def test_win32_layout_and_declaration():
    assert C.sizeof(p._FileId128) == 16
    assert p._FileId128.identifier.offset == 0
    assert C.sizeof(p._FileIdInfo) == 24
    assert C.alignment(p._FileIdInfo) == 8
    assert p._FileIdInfo.volume_serial_number.offset == 0
    assert p._FileIdInfo.file_id.offset == 8
    assert p._k.GetFileInformationByHandleEx.argtypes == [
        W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
    assert p._k.GetFileInformationByHandleEx.restype is W.BOOL


def test_injected_full_128_bit_id_and_volume_preserved(rules, monkeypatch):
    with p.authorize_input(rules, "data.txt") as token:
        expected = bytes(range(0x80, 0x90))
        seen = []

        def query(handle, info_class, result, length):
            assert handle == token._handles[-1].value
            assert info_class == 18 and length == 24
            seen.append(handle)
            info = C.cast(result, C.POINTER(p._FileIdInfo)).contents
            info.volume_serial_number = 0xFEDCBA9876543210
            info.file_id.identifier[:] = expected
            return True

        monkeypatch.setattr(p._k, "GetFileInformationByHandleEx", query)
        result = p.describe_authorized_input(token)
        assert result.file_id == expected
        assert result.volume_serial_number == 0xFEDCBA9876543210
        assert len(seen) == 1


def test_injected_filetime_integer_precision(rules, monkeypatch):
    with p.authorize_input(rules, "data.txt") as token:
        def mutation(info):
            info.write.dwHighDateTime = 0x01FFFFFF
            info.write.dwLowDateTime = 0xFEDCBA98

        inject_info(monkeypatch, mutation, at=2)
        assert p.describe_authorized_input(token).last_write_time_100ns == 0x01FFFFFFFEDCBA98


@pytest.mark.parametrize("at", [1, 2, 3])
@pytest.mark.parametrize("size,error", [
    (4, p.PathAccessError), (6, p.PathAccessError),
    (11, p.PathResourceError), (1 << 32, p.PathResourceError)])
def test_injected_size_change_classification(rules, monkeypatch, at, size, error):
    with p.authorize_input(rules, "data.txt") as token:
        baseline = state(token)

        def mutation(info):
            info.size_high, info.size_low = size >> 32, size & 0xFFFFFFFF

        inject_info(monkeypatch, mutation, at)
        with pytest.raises(error):
            p.describe_authorized_input(token)
        assert state(token) == baseline


@pytest.mark.parametrize("at", [1, 2, 3])
def test_injected_legacy_identity_change_rejected(rules, monkeypatch, at):
    with p.authorize_input(rules, "data.txt") as token:
        baseline = state(token)

        def mutation(info):
            info.id_low ^= 1

        inject_info(monkeypatch, mutation, at)
        with pytest.raises(p.PathAccessError, match="identity changed"):
            p.describe_authorized_input(token)
        assert state(token) == baseline


@pytest.mark.parametrize("field,value,error", [
    ("attributes", 0x400, p.PathLinkError),
    ("attributes", 0x10, p.PathTypeError),
    ("links", 2, p.PathLinkError)])
def test_injected_intermediate_metadata_rejected(rules, monkeypatch, field, value, error):
    with p.authorize_input(rules, "data.txt") as token:
        inject_info(monkeypatch, lambda info: setattr(info, field, value), at=2)
        with pytest.raises(error):
            p.describe_authorized_input(token)


@pytest.mark.parametrize("code", [5, 50, 87])
def test_injected_extended_query_failure_no_fallback(rules, monkeypatch, code):
    with p.authorize_input(rules, "data.txt") as token:
        baseline = state(token)
        calls = []

        def fail(*args):
            calls.append(args)
            C.set_last_error(code)
            return False

        monkeypatch.setattr(p._k, "GetFileInformationByHandleEx", fail)
        with pytest.raises(p.PathAccessError) as caught:
            p.describe_authorized_input(token)
        assert caught.value.__cause__.winerror == code
        assert len(calls) == 1
        assert state(token) == baseline


def test_injected_intermediate_legacy_query_failure(rules, monkeypatch):
    with p.authorize_input(rules, "data.txt") as token:
        original = p._k.GetFileInformationByHandle
        calls = []

        def query(handle, result):
            calls.append(handle)
            if len(calls) == 2:
                C.set_last_error(5)
                return False
            return original(handle, result)

        monkeypatch.setattr(p._k, "GetFileInformationByHandle", query)
        with pytest.raises(p.PathAccessError) as caught:
            p.describe_authorized_input(token)
        assert caught.value.__cause__.winerror == 5


def test_no_path_reopen_duplicate_or_consume(rules, monkeypatch):
    with p.authorize_input(rules, "data.txt") as token:
        baseline = state(token)

        def forbidden(*args, **kwargs):
            pytest.fail("describe must only query the existing handle")

        with monkeypatch.context() as patch:
            for name in ("_open", "_child", "_root", "_consume"):
                patch.setattr(p, name, forbidden)
            patch.setattr(p._nt, "NtCreateFile", forbidden)
            patch.setattr(p._k, "DuplicateHandle", forbidden)
            patch.setattr(builtins, "open", forbidden)
            patch.setattr(Path, "open", forbidden)
            assert p.describe_authorized_input(token).size_bytes == 5
        assert state(token) == baseline


@pytest.mark.parametrize("closer", ["token", "stream"])
def test_query_holds_lock_until_result_then_close(rules, monkeypatch, closer):
    token = p.authorize_input(rules, "data.txt")
    stream = p.open_input(token)
    entered, release, close_requested, closed = (threading.Event() for _ in range(4))
    original = p._k.GetFileInformationByHandleEx

    def query(*args):
        # CPython RLock ownership assertion makes lock coverage explicit.
        assert rules._lock._is_owned()
        entered.set()
        assert release.wait(10), "query release timed out"
        return original(*args)

    def close():
        close_requested.set()
        (token if closer == "token" else stream).close()
        closed.set()

    monkeypatch.setattr(p._k, "GetFileInformationByHandleEx", query)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            future_query = pool.submit(p.describe_authorized_input, token)
            try:
                assert entered.wait(10)
                future_close = pool.submit(close)
                assert close_requested.wait(10)
                assert not closed.is_set()
            finally:
                release.set()
            assert future_query.result(timeout=10).size_bytes == 5
            future_close.result(timeout=10)
        assert closed.is_set() and stream.closed
        assert rules._state["active"] == 0
        with pytest.raises(p.PathAccessError):
            p.describe_authorized_input(token)
    finally:
        release.set()
        stream.close()


@pytest.mark.parametrize("closer", ["token", "stream"])
def test_close_wins_before_waiting_query(rules, monkeypatch, closer):
    token = p.authorize_input(rules, "data.txt")
    stream = p.open_input(token)
    requested = threading.Event()

    def query():
        requested.set()
        return p.describe_authorized_input(token)

    def forbidden(*args):
        pytest.fail("closed token must be rejected before querying a handle")

    monkeypatch.setattr(p._k, "GetFileInformationByHandleEx", forbidden)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with rules._lock:
                future = pool.submit(query)
                assert requested.wait(10)
                (token if closer == "token" else stream).close()
            with pytest.raises(p.PathAccessError):
                future.result(timeout=10)
        assert stream.closed and rules._state["active"] == 0
    finally:
        stream.close()

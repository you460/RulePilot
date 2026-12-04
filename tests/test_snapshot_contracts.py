"""Pure B-0 value tests. No live capabilities, Windows fixtures or competition data."""
import builtins
from dataclasses import FrozenInstanceError, fields, is_dataclass, replace
import importlib.util
import inspect
import io
import os
import sys
import subprocess
from types import FunctionType, ModuleType
from uuid import UUID

import pytest

# Lexical import setup only; no resolve(), filesystem fixture or environment edit.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend"))
from app.security import snapshot_contracts as c


def uid(number):
    return UUID(int=number)


def policy(module=c, **changes):
    # Explicit test inputs only, not production-approved defaults.
    values = dict(max_files=256, max_subdirectories=128, max_directory_depth=16,
                  max_input_bytes=64 * 1024 * 1024, max_total_bytes=256 * 1024 * 1024,
                  max_open_handles=8192, max_concurrent_tasks=1,
                  enumeration_deadline_seconds=60, copy_deadline_seconds=300,
                  copy_chunk_bytes=65536)
    values.update(changes)
    return module.SnapshotPolicy(**values)


def graph(module=c):
    m = module
    source = m.SourceRef(manager_id=uid(1), manager_epoch=uid(2), source_id=uid(3))
    frozen = m.FrozenSourceRef(source_ref=source, freeze_id=uid(4))
    job = m.JobRef(manager_id=uid(1), manager_epoch=uid(2), job_id=uid(5))
    lease_ref = m.LeaseRef(job_ref=job, lease_id=uid(6))
    worker = m.WorkerRef(job_ref=job, worker_id=uid(7), launch_id=uid(8))

    def record(number, issuer=20, epoch=21):
        return m.RecordRef(issuer_id=uid(issuer), issuer_epoch=uid(epoch), record_id=uid(number))

    def identity(number, kind=m.EntryKind.FILE, size=3, volume=7):
        return m.EntryIdentity(volume_serial_number=volume, file_id=bytes([number]) * 16,
                               size_bytes=size, file_type=kind,
                               attributes=0x10 if kind is m.EntryKind.DIRECTORY else 0x80,
                               link_count=1, last_write_time_100ns=100)

    root = identity(1, m.EntryKind.DIRECTORY, 0)
    directory = m.SnapshotEntry(ref=m.EntryRef(job_ref=job, entry_id=uid(11), approval_revision=1),
                               relative_path="sub", identity=identity(2, m.EntryKind.DIRECTORY, 0))
    entry = m.SnapshotEntry(ref=m.EntryRef(job_ref=job, entry_id=uid(12), approval_revision=1),
                           relative_path="sub/data.json", identity=identity(3))
    receipt = m.ImportReceipt(
        issuer_id=uid(20), host_epoch=uid(21), import_session_id=uid(22),
        source_version_id=source.source_id, import_revision=1,
        managed_root_ref=record(23), root_identity=root, inventory_revision=1,
        quiescence_record_ref=record(24), issuance_sequence=1)
    version = m.SourceVersion(ref=source, receipt=receipt, expected_entries=[
        m.EntryObservation(relative_path=e.relative_path, identity=e.identity)
        for e in (directory, entry)], state=m.SourceState.FROZEN, active_source_leases=1)
    approved = m.ApprovedInputSet(job_ref=job, source_ref=frozen, revision=1,
                                 entries=[directory, entry])
    copy = m.CopyRecord(entry_ref=entry.ref, source_identity=entry.identity,
                        snapshot_identity=identity(4, volume=9), size_bytes=3,
                        source_sha256="a" * 64, snapshot_sha256="a" * 64)
    inventory = m.SnapshotInventory(approved_inputs=approved, revision=1, copies=[copy])
    job_value = m.SnapshotJob(
        ref=job, source_ref=frozen, policy=policy(m), policy_approval_ref=record(25),
        state=m.SnapshotState.CREATING, approved_inputs=approved, inventory_revision=1,
        cancel_requested=False, verification_status=m.VerificationStatus.NOT_STARTED,
        failure_record=None, active_operation_ref=None, budget_reservation_ref=record(26))
    lease = m.SnapshotLease(ref=lease_ref, worker_ref=worker, deadline_monotonic_ns=1000,
                           accept_results=True, resource_status=m.LeaseStatus.HELD)
    completion = m.WorkerCompletion(
        runner_id=uid(30), runner_epoch=uid(31), lease_ref=lease_ref, worker_ref=worker,
        process_tree_exit_record=record(32, 30, 31), transport_exit_record=record(33, 30, 31),
        exit_code=0, cancel_requested=False, timed_out=False, result_bytes=b"{}",
        stderr_bytes=b"", output_limit_bytes=128, observed_at_monotonic_ns=200)
    verified = m.VerificationReceipt(
        job_ref=job, inventory_revision=1, completion=completion,
        verified_scopes=["snapshot_integrity"], observed_at_monotonic_ns=201)
    failure = m.FailureRecord(category="copy", message="injected failure", cause_record_ref=None)
    cleanup = m.CleanupReceipt(
        job_ref=job, attempt=1, status="cleaned", original_outcome="verified",
        remaining_resource_refs=[], failures=[], observed_at_monotonic_ns=300)
    return dict(source=source, frozen=frozen, job=job, lease_ref=lease_ref, worker=worker,
                root=root, directory=directory, entry=entry, receipt=receipt,
                version=version, approved=approved, copy=copy, inventory=inventory,
                job_value=job_value, lease=lease, completion=completion,
                verified=verified, cleanup=cleanup, failure=failure, identity=identity,
                record=record)


@pytest.fixture
def g():
    return graph()


def test_exact_states_and_unknown_rejected():
    expected = ("CREATING", "SEALED", "HASHING", "VERIFIED", "FAILED", "CLEANUP_PENDING", "CLEANED")
    assert tuple(s.value for s in c.SnapshotState) == expected
    for value in ("READY", "", None, 1):
        with pytest.raises(ValueError):
            c.SnapshotState(value)


@pytest.mark.parametrize("key", [
    "source", "frozen", "job", "lease_ref", "worker", "root", "directory", "entry",
    "receipt", "version", "approved", "copy", "inventory", "job_value", "lease",
    "completion", "verified", "cleanup", "failure",
])
def test_public_values_are_frozen_and_slotted(g, key):
    value = g[key]
    assert is_dataclass(value) and not hasattr(value, "__dict__")
    with pytest.raises(FrozenInstanceError):
        setattr(value, fields(value)[0].name, None)
    assert hash(value) == hash(value)


def test_mutable_collections_are_detached_recursively(g):
    entries = [g["directory"], g["entry"]]
    approved = replace(g["approved"], entries=entries)
    copies = [g["copy"]]
    inventory = replace(g["inventory"], approved_inputs=approved, copies=copies)
    scopes = ["snapshot_integrity"]
    verified = replace(g["verified"], verified_scopes=scopes)
    resources, failures = [g["record"](99)], [g["failure"]]
    cleanup = replace(g["cleanup"], status="pending",
                      remaining_resource_refs=resources, failures=failures)
    observations = list(g["version"].expected_entries)
    version = replace(g["version"], expected_entries=observations)
    for sequence in (entries, copies, scopes, resources, failures, observations):
        sequence.clear()
    assert len(inventory.approved_inputs.entries) == 2 and len(inventory.copies) == 1
    assert verified.verified_scopes == ("snapshot_integrity",)
    assert cleanup.remaining_resource_refs and cleanup.failures
    assert len(version.expected_entries) == 2
    with pytest.raises(FrozenInstanceError):
        inventory.copies[0].snapshot_identity.size_bytes = 4


@pytest.mark.parametrize("bad", [{}, [1], io.BytesIO(), object()])
def test_nested_mutable_or_resource_values_rejected(g, bad):
    with pytest.raises(c.ContractError):
        replace(g["entry"], identity=bad)
    with pytest.raises(c.ContractError):
        replace(g["completion"], result_bytes=bad)
    with pytest.raises(c.ContractError):
        replace(g["inventory"], copies=[bad])


@pytest.mark.parametrize("bad", ["00000000-0000-0000-0000-000000000001", "", uid(0), 1, True, None])
@pytest.mark.parametrize("name", ["manager_id", "manager_epoch", "source_id"])
def test_reference_uuid_fields_are_strict(g, name, bad):
    with pytest.raises(c.ContractError):
        replace(g["source"], **{name: bad})


def test_refs_are_addresses_not_authority(g):
    clone = replace(g["source"])
    assert clone == g["source"] and clone is not g["source"]
    # Equality is deliberately NOT proof of registry issuance.
    assert not hasattr(clone, "authorized") and not hasattr(clone, "trusted")
    with pytest.raises(c.ContractError):
        replace(g["frozen"], source_ref=uid(3))
    foreign = replace(g["source"], manager_epoch=uid(99))
    assert foreign != g["source"]
    with pytest.raises(c.ContractError, match="epoch"):
        replace(g["approved"], source_ref=replace(g["frozen"], source_ref=foreign))


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "a" * 65, "g" * 64,
                                 "sha256:" + "a" * 64, "a" * 64 + "\n", "", None, b"a" * 64])
def test_invalid_sha256(bad):
    with pytest.raises(c.ContractError):
        c.validate_sha256(bad)


@pytest.mark.parametrize("digest", ["0" * 64, "abcdef0123456789" * 4])
def test_valid_sha256(digest):
    assert c.validate_sha256(digest) == digest


@pytest.mark.parametrize("path", ["a.json", "sub/data.json", ".hidden", "sub/.hidden",
                                 "\u5546\u54c1/\u8bc1\u636e.json", "\U0001f4e6.png", "x" * 255])
def test_relative_names_preserved(path):
    assert c.validate_relative_path(path) == path


@pytest.mark.parametrize("bad", [
    "/x", "C:/x", "C:x", r"C:\x", r"\\server\share\x", r"\\?\C:\x", r"\\.\NUL",
    "../x", "sub/../x", "sub/./x", "./x", "", "sub//x", "sub/", r"sub\x",
    "x:stream", "x.", "x ", "sub./x", "sub /x", "CON", "nul.txt", "COM1.txt", "LPT9",
    "COM\u00b9.txt", "LPT\u00b2", "CONIN$", "CONOUT$.txt", "x\n", "x\x00y", "x\x7fy",
    "x\ud800", "\udfff", "x?y", "x*y", "x|y", 'x"y', "x<y", "x>y", "LONGNA~1",
    "x" * 256, "\U0001f4e6" * 128, "/".join(["x"] * 2049), None, b"x",
])
def test_bad_relative_paths(bad):
    with pytest.raises(c.ContractError):
        c.validate_relative_path(bad)


@pytest.mark.parametrize("paths", [
    ["x", "x"], ["A/x", "a/y"], ["File", "file"],
    ["caf\u00e9/a", "cafe\u0301/b"], ["Stra\u00dfe/a", "STRASSE/b"],
])
def test_duplicate_and_conservative_normalization_conflicts(paths):
    with pytest.raises(c.ContractError):
        c.validate_relative_paths(paths)


def test_collection_is_detached_and_not_silently_normalized():
    names = ["sub/file", ".hidden"]
    result = c.validate_relative_paths(names)
    names.clear()
    assert result == ("sub/file", ".hidden")


ZERO_ALLOWED = ["max_files", "max_subdirectories", "max_directory_depth",
                "max_input_bytes", "max_total_bytes"]
POSITIVE = ["max_open_handles", "max_concurrent_tasks", "enumeration_deadline_seconds",
            "copy_deadline_seconds", "copy_chunk_bytes"]


@pytest.mark.parametrize("name", ZERO_ALLOWED + POSITIVE)
@pytest.mark.parametrize("bad", [-1, True, False, 1.0, float("nan"), float("inf"), "1", None, 1 << 63])
def test_policy_type_range_errors(name, bad):
    with pytest.raises(c.ContractError):
        policy(**{name: bad})


@pytest.mark.parametrize("name", ZERO_ALLOWED)
def test_documented_zero_budget_is_allowed(name):
    changes = {name: 0}
    if name == "max_total_bytes":
        changes["max_input_bytes"] = 0
    assert getattr(policy(**changes), name) == 0


@pytest.mark.parametrize("name", POSITIVE)
def test_positive_budget_cannot_be_zero(name):
    with pytest.raises(c.ContractError):
        policy(**{name: 0})


def test_policy_has_no_production_defaults_or_approval():
    with pytest.raises(TypeError):
        c.SnapshotPolicy()
    candidate = policy()
    assert candidate.max_open_handles == 8192
    assert not hasattr(candidate, "approved")
    assert all(f.default is __import__("dataclasses").MISSING for f in fields(candidate) if f.init)
    assert (candidate.parallel_files, candidate.active_input_tokens, candidate.active_output_tokens) == (1, 1, 1)
    with pytest.raises(TypeError):
        policy(parallel_files=2)
    with pytest.raises(FrozenInstanceError):
        candidate.max_open_handles = 9000


def test_explicit_budget_formula_and_boundaries():
    args = dict(max_files=256, max_subdirectories=128, max_directory_depth=16,
                existing_handles=10, policy_root_handles=30, root_handles=20, other_handles=40)
    assert c.required_handle_budget(**args) == 669
    # Caller must provide P/R/K, even if explicitly zero in a synthetic example.
    for name in args:
        missing = dict(args)
        del missing[name]
        with pytest.raises(TypeError):
            c.required_handle_budget(**missing)
        with pytest.raises(c.ContractError):
            c.required_handle_budget(**{**args, name: True})
    with pytest.raises(c.ContractError):
        c.required_handle_budget(**{**args, "existing_handles": c.MAX_BUDGET})


def test_allowed_file_names_exclude_directories_and_counts(g):
    approved = g["approved"]
    assert approved.allowed_files == frozenset({"sub/data.json"})
    assert approved.file_count == 1 and approved.subdirectory_count == 1
    assert approved.total_bytes == 3
    assert g["directory"].depth == 1 and g["entry"].depth == 1
    assert replace(approved, entries=[]).allowed_files == frozenset()
    only_directory = replace(approved, entries=[g["directory"]])
    assert only_directory.file_count == 0 and only_directory.subdirectory_count == 1


def test_duplicate_refs_paths_and_file_directory_conflicts(g):
    directory, entry = g["directory"], g["entry"]
    with pytest.raises(c.ContractError, match="EntryRef"):
        replace(g["approved"], entries=[directory, entry, replace(entry, relative_path="sub/other")])
    with pytest.raises(c.ContractError, match="Duplicate relative"):
        replace(g["approved"], entries=[directory, entry, replace(entry, ref=replace(entry.ref, entry_id=uid(80)))])
    with pytest.raises(c.ContractError):
        replace(g["approved"], entries=[replace(directory, identity=g["identity"](50)), entry])
    with pytest.raises(c.ContractError, match="parent"):
        replace(g["approved"], entries=[entry])
    with pytest.raises(c.ContractError):
        replace(g["approved"], entries=[directory, replace(entry, relative_path="sub")])


@pytest.mark.parametrize("change", ["job", "epoch", "revision"])
def test_entry_binding_mismatch(g, change):
    ref = g["entry"].ref
    if change == "revision":
        ref = replace(ref, approval_revision=2)
    else:
        field = "job_id" if change == "job" else "manager_epoch"
        ref = replace(ref, job_ref=replace(ref.job_ref, **{field: uid(90)}))
    with pytest.raises(c.ContractError):
        replace(g["approved"], entries=[g["directory"], replace(g["entry"], ref=ref)])


def test_separate_source_and_copy_identity_and_content(g):
    record = g["copy"]
    assert record.source_identity.file_id != record.snapshot_identity.file_id
    assert record.source_identity.volume_serial_number != record.snapshot_identity.volume_serial_number
    assert record.source_sha256 == record.snapshot_sha256
    assert g["inventory"].complete
    assert not replace(g["inventory"], copies=[]).complete
    with pytest.raises(c.ContractError):
        replace(record, snapshot_sha256="b" * 64)
    with pytest.raises(c.ContractError):
        replace(record, size_bytes=2)
    with pytest.raises(c.ContractError):
        replace(record, snapshot_identity=replace(record.snapshot_identity, size_bytes=4))
    with pytest.raises(c.ContractError):
        replace(g["inventory"], copies=[record, record])
    with pytest.raises(c.ContractError):
        replace(g["inventory"], copies=[replace(record, source_identity=g["identity"](80))])


@pytest.mark.parametrize("field,bad", [
    ("file_id", bytes(15)), ("file_id", bytes(17)), ("file_id", bytearray(16)),
    ("volume_serial_number", -1), ("volume_serial_number", 1 << 64),
    ("size_bytes", True), ("size_bytes", -1), ("size_bytes", 1 << 63),
    ("attributes", 1 << 32), ("attributes", 0x400), ("attributes", 0x10),
    ("link_count", 0), ("link_count", 2), ("last_write_time_100ns", 1 << 64),
    ("file_type", "regular_file"),
])
def test_identity_types_ranges_and_rejected_observations(g, field, bad):
    with pytest.raises(c.ContractError):
        replace(g["entry"].identity, **{field: bad})


def test_native_id_and_unsigned_metadata_preserved(g):
    original = bytes(range(16))
    value = replace(g["entry"].identity, file_id=original,
                    volume_serial_number=(1 << 64) - 1,
                    last_write_time_100ns=(1 << 64) - 1)
    assert value.file_id == original and value.file_id[8:] == original[8:]
    assert value.volume_serial_number == (1 << 64) - 1


def test_import_receipt_requires_bound_records_but_does_not_issue_trust(g):
    receipt = g["receipt"]
    assert receipt.import_session_id and receipt.host_epoch
    assert not hasattr(receipt, "trusted") and not hasattr(receipt, "active_writers")
    assert replace(receipt) == receipt  # clonable values, not issuer registration
    for name in ("quiescence_record_ref", "managed_root_ref"):
        with pytest.raises(c.ContractError):
            replace(receipt, **{name: None})
        with pytest.raises(c.ContractError):
            replace(receipt, **{name: g["record"](99, epoch=90)})
    with pytest.raises(c.ContractError):
        replace(receipt, root_identity=g["entry"].identity)
    with pytest.raises(c.ContractError):
        replace(g["version"], receipt=replace(receipt, source_version_id=uid(90)))
    with pytest.raises(c.ContractError):
        replace(g["version"], expected_entries=[
            c.EntryObservation(relative_path="x", identity=g["identity"](60, volume=99))])


def test_worker_records_require_all_bindings(g):
    completion = g["completion"]
    assert completion.worker_ref.launch_id and completion.lease_ref == g["lease_ref"]
    for name in ("process_tree_exit_record", "transport_exit_record"):
        for invalid in (None, False, {}, g["record"](60)):
            with pytest.raises(c.ContractError):
                replace(completion, **{name: invalid})
    foreign = replace(g["job"], manager_epoch=uid(90))
    with pytest.raises(c.ContractError):
        replace(completion, worker_ref=replace(g["worker"], job_ref=foreign))
    with pytest.raises(c.ContractError):
        replace(g["lease"], worker_ref=replace(g["worker"], job_ref=foreign))
    with pytest.raises(c.ContractError):
        replace(g["verified"], completion={"exit_code": 0, "trusted": True})
    assert not hasattr(completion, "trusted")
    # Data can describe an observation, but a forged record address is not proof.
    assert replace(completion) == completion


@pytest.mark.parametrize("field,value", [("cancel_requested", True), ("timed_out", True), ("exit_code", 1)])
def test_late_success_after_cancellation_timeout_or_failure_rejected(g, field, value):
    """WorkerCompletion flags only, not a cancellation-event lifecycle."""
    completion = replace(g["completion"], **{field: value, "result_bytes": b'{"success":true}'})
    with pytest.raises(c.ContractError):
        replace(g["verified"], completion=completion)


def test_completion_bytes_and_temporal_consistency(g):
    with pytest.raises(c.ContractError):
        replace(g["completion"], output_limit_bytes=1)
    with pytest.raises(c.ContractError):
        replace(g["completion"], exit_code=-1)
    with pytest.raises(c.ContractError):
        replace(g["completion"], exit_code=True)
    with pytest.raises(c.ContractError):
        replace(g["verified"], observed_at_monotonic_ns=199)
    for scopes in ([], ["unknown"], ["snapshot_integrity"] * 2):
        with pytest.raises(c.ContractError):
            replace(g["verified"], verified_scopes=scopes)


def test_job_and_cleanup_internal_claim_consistency(g):
    with pytest.raises(c.ContractError):
        replace(g["job_value"], state="CREATING")
    with pytest.raises(c.ContractError):
        replace(g["job_value"], state=c.SnapshotState.FAILED)
    with pytest.raises(c.ContractError):
        replace(g["job_value"], state=c.SnapshotState.VERIFIED)
    with pytest.raises(c.ContractError):
        replace(g["job_value"], cancel_requested=True, verification_status=c.VerificationStatus.PASSED)
    failed = replace(g["job_value"], state=c.SnapshotState.FAILED, failure_record=g["failure"])
    assert failed.state is c.SnapshotState.FAILED
    with pytest.raises(c.ContractError):
        replace(g["cleanup"], remaining_resource_refs=[g["record"](90)])
    with pytest.raises(c.ContractError):
        replace(g["cleanup"], status="pending")
    pending = replace(g["cleanup"], status="pending", failures=[g["failure"]])
    assert pending.original_outcome == "verified"
    with pytest.raises(c.ContractError):
        replace(g["cleanup"], remaining_resource_refs=[g["record"](90)] * 2, status="pending")


def test_no_runtime_authority_or_state_machine_is_implemented():
    for name in ("SnapshotManager", "WorkerRunner", "HostImportManager",
                 "register_source_version", "create_snapshot", "authorize_input",
                 "verify_snapshot", "release_snapshot", "cleanup_snapshot"):
        assert not hasattr(c, name)
    for value in c.__dict__.values():
        if isinstance(value, ModuleType):
            assert value.__name__ in {"re", "unicodedata"}
    forbidden = {"open", "resolve", "scandir", "walk", "WinDLL", "ctypes",
                 "read_bytes", "write_bytes", "mkdir", "getenv", "putenv"}
    def check_function(fn):
        assert not forbidden.intersection(fn.__code__.co_names)
    for value in c.__dict__.values():
        if isinstance(value, FunctionType) and value.__module__ == c.__name__:
            check_function(value)
        elif inspect.isclass(value) and value.__module__ == c.__name__:
            for member in value.__dict__.values():
                if isinstance(member, FunctionType):
                    check_function(member)


def test_fresh_import_and_value_operations_have_no_side_effects():
    # A fresh interpreter preserves the original no-import assertions even when
    # other test modules have already imported A1/A2 during full-suite collection.
    result = subprocess.run(
        [sys.executable, "-B", "-c",
         "import encodings.utf_16_le, runpy, sys; scope = runpy.run_path(sys.argv[1]); "
         "scope['_check_fresh_import_and_value_operations_have_no_side_effects']()",
         os.path.abspath(__file__)],
        capture_output=True, text=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    assert result.returncode == 0, result.stdout + result.stderr


def _check_fresh_import_and_value_operations_have_no_side_effects():
    """Allow only Python's read-only load of this source; deny other file access."""
    name = "_rulepilot_contracts_purity"
    spec = importlib.util.spec_from_file_location(name, c.__file__)
    module = importlib.util.module_from_spec(spec)
    permitted = {os.path.normcase(os.path.abspath(p))
                 for p in (c.__file__, c.__cached__) if p}
    observed = []
    active = [False]

    def audit(event, args):
        if not active[0]:
            return
        if event == "open":
            path, mode, flags = args
            writes = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            if (writes or not isinstance(path, str)
                    or os.path.normcase(os.path.abspath(path)) not in permitted):
                raise AssertionError(f"Unexpected filesystem access: {event}")
            observed.append("import-read")
        if (event.startswith(("ctypes.", "subprocess."))
                or event in {"os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.link",
                             "os.symlink", "os.chmod", "os.putenv", "os.unsetenv", "os.system"}):
            raise AssertionError(f"Forbidden side effect: {event}")

    sys.addaudithook(audit)
    sys.modules[name] = module
    environment = dict(os.environ)
    try:
        active[0] = True
        spec.loader.exec_module(module)
        values = graph(module)
        assert values["inventory"].complete
        module.validate_relative_path("\u5546\u54c1/.data")
        assert module.validate_sha256("b" * 64) == "b" * 64
        assert module.required_handle_budget(
            max_files=0, max_subdirectories=0, max_directory_depth=0,
            existing_handles=0, policy_root_handles=0, root_handles=0, other_handles=0) == 9
    finally:
        active[0] = False
        sys.modules.pop(name, None)
    assert observed and dict(os.environ) == environment
    assert "app.security.path_policy" not in sys.modules
    assert "app.protocol.official" not in sys.modules



@pytest.mark.parametrize("single,total", [(0, 0), (0, 1), (1, 1), (1, 2),
                                          (c.MAX_BUDGET, c.MAX_BUDGET)])
def test_input_budget_within_total(single, total):
    value = policy(max_input_bytes=single, max_total_bytes=total)
    assert (value.max_input_bytes, value.max_total_bytes) == (single, total)


@pytest.mark.parametrize("single,total", [(1, 0), (2, 1),
                                          (c.MAX_BUDGET, c.MAX_BUDGET - 1)])
def test_input_budget_exceeding_total_rejected(single, total):
    with pytest.raises(c.ContractError, match="max_input_bytes"):
        policy(max_input_bytes=single, max_total_bytes=total)


@pytest.mark.parametrize("status,accept", [
    (c.LeaseStatus.HELD, True), (c.LeaseStatus.HELD, False),
    (c.LeaseStatus.RELEASED, False),
])
def test_lease_result_acceptance_valid_combinations(g, status, accept):
    value = replace(g["lease"], resource_status=status, accept_results=accept)
    assert value.resource_status is status and value.accept_results is accept


def test_released_lease_cannot_accept_results(g):
    with pytest.raises(c.ContractError, match="RELEASED"):
        replace(g["lease"], resource_status=c.LeaseStatus.RELEASED, accept_results=True)


@pytest.mark.parametrize("attributes", [0x40, 0x41, 0x42, 0x60, 0xC0])
def test_device_attribute_rejected(g, attributes):
    with pytest.raises(c.ContractError, match="Device"):
        replace(g["entry"].identity, attributes=attributes)


@pytest.mark.parametrize("attributes", [0x81, 0x82, 0xA0, 0x180, 0x80000080])
def test_normal_combined_attribute_rejected(g, attributes):
    with pytest.raises(c.ContractError, match="NORMAL"):
        replace(g["entry"].identity, attributes=attributes)


@pytest.mark.parametrize("attributes,message", [(0x50, "Device"), (0x90, "NORMAL")])
def test_invalid_directory_device_or_normal_attributes(g, attributes, message):
    with pytest.raises(c.ContractError, match=message):
        replace(g["directory"].identity, attributes=attributes)


@pytest.mark.parametrize("attributes", [0, 0x80, 0x01, 0x02, 0x03, 0x22, 0x100, 0x80000000])
def test_other_file_attributes_remain_accepted(g, attributes):
    assert replace(g["entry"].identity, attributes=attributes).attributes == attributes


@pytest.mark.parametrize("attributes", [0x10, 0x12, 0x13, 0x30])
def test_ordinary_directory_attributes_remain_accepted(g, attributes):
    assert replace(g["directory"].identity, attributes=attributes).attributes == attributes


# Approved contract matrix, expressed independently of implementation internals.
JOB_VERIFICATION_MATRIX = [
    ("CREATING", {"NOT_STARTED"}),
    ("SEALED", {"NOT_STARTED"}),
    ("HASHING", {"NOT_STARTED", "IN_PROGRESS"}),
    ("VERIFIED", {"PASSED"}),
    ("FAILED", {"NOT_STARTED", "FAILED", "ABORTED"}),
    ("CLEANUP_PENDING", {"NOT_STARTED", "PASSED", "FAILED", "ABORTED"}),
    ("CLEANED", {"NOT_STARTED", "PASSED", "FAILED", "ABORTED"}),
]


@pytest.mark.parametrize("state,allowed", JOB_VERIFICATION_MATRIX)
@pytest.mark.parametrize("verification", ["NOT_STARTED", "IN_PROGRESS", "PASSED", "FAILED", "ABORTED"])
@pytest.mark.parametrize("cancelled", [False, True])
def test_job_verification_matrix(g, state, allowed, verification, cancelled):
    """Single-object combinations only; no history or transition is verified."""
    # Use only approved fixtures; this is not a matrix of record legality.
    # Failed cleanup retains its record; successful verification uses None.
    # Other record combinations remain undecided and are not exercised here.
    failed_fixture = state == "FAILED" or (
        state in {"CLEANUP_PENDING", "CLEANED"}
        and verification in {"NOT_STARTED", "FAILED", "ABORTED"}
    )
    changes = dict(state=c.SnapshotState(state),
                   verification_status=c.VerificationStatus(verification),
                   cancel_requested=cancelled,
                   failure_record=g["failure"] if failed_fixture else None)
    if verification not in allowed or (cancelled and verification == "PASSED"):
        with pytest.raises(c.ContractError):
            replace(g["job_value"], **changes)
    else:
        value = replace(g["job_value"], **changes)
        assert value.state.value == state
        assert value.verification_status.value == verification
        assert value.cancel_requested is cancelled


def test_verification_completion_requires_consistent_pair_update(g):
    """Reject inconsistent values; this does not prove atomic runtime publication."""
    verifying = replace(g["job_value"], state=c.SnapshotState.HASHING,
                        verification_status=c.VerificationStatus.IN_PROGRESS)
    with pytest.raises(c.ContractError, match="inconsistent"):
        replace(verifying, verification_status=c.VerificationStatus.PASSED)
    with pytest.raises(c.ContractError, match="inconsistent"):
        replace(verifying, state=c.SnapshotState.VERIFIED)
    verified = replace(verifying, state=c.SnapshotState.VERIFIED,
                       verification_status=c.VerificationStatus.PASSED)
    pending = replace(verified, state=c.SnapshotState.CLEANUP_PENDING)
    cleaned = replace(pending, state=c.SnapshotState.CLEANED)
    assert verified.verification_status is pending.verification_status is cleaned.verification_status
    assert cleaned.verification_status is c.VerificationStatus.PASSED
    assert verifying.verification_status is c.VerificationStatus.IN_PROGRESS


def test_aborted_claim_does_not_prove_resource_convergence(g):
    active = g["record"](91)
    aborted = replace(g["job_value"], state=c.SnapshotState.FAILED,
                      verification_status=c.VerificationStatus.ABORTED,
                      cancel_requested=True, failure_record=g["failure"],
                      active_operation_ref=active)
    pending = replace(aborted, state=c.SnapshotState.CLEANUP_PENDING)
    assert pending.active_operation_ref is active
    assert pending.budget_reservation_ref is g["job_value"].budget_reservation_ref
    assert g["lease"].resource_status is c.LeaseStatus.HELD
    with pytest.raises(c.ContractError, match="Cancellation"):
        replace(aborted, state=c.SnapshotState.VERIFIED,
                verification_status=c.VerificationStatus.PASSED)


@pytest.mark.parametrize("verification", [
    c.VerificationStatus.NOT_STARTED, c.VerificationStatus.FAILED, c.VerificationStatus.ABORTED,
])
def test_failed_job_record_can_be_retained_in_pending_cleanup(g, verification):
    """replace() constructs values; it does not exercise a Manager transition."""
    original = g["failure"]
    failed = replace(g["job_value"], state=c.SnapshotState.FAILED,
                     verification_status=verification, failure_record=original)
    pending = replace(failed, state=c.SnapshotState.CLEANUP_PENDING)
    assert failed.failure_record is pending.failure_record is original
    assert pending.verification_status is verification
    assert failed.state is c.SnapshotState.FAILED


@pytest.mark.parametrize("verification", [
    c.VerificationStatus.NOT_STARTED, c.VerificationStatus.FAILED, c.VerificationStatus.ABORTED,
])
def test_failed_job_record_can_be_retained_after_cleanup(g, verification):
    """Cleanup completion does not rewrite the original task outcome."""
    original = g["failure"]
    failed = replace(g["job_value"], state=c.SnapshotState.FAILED,
                     verification_status=verification, failure_record=original)
    pending = replace(failed, state=c.SnapshotState.CLEANUP_PENDING)
    cleaned = replace(pending, state=c.SnapshotState.CLEANED)
    receipt = replace(g["cleanup"], original_outcome="failed")
    assert failed.failure_record is pending.failure_record is cleaned.failure_record is original
    assert cleaned.verification_status is verification
    assert cleaned.verification_status is not c.VerificationStatus.PASSED
    assert receipt.job_ref == cleaned.ref
    assert receipt.status == "cleaned" and receipt.original_outcome == "failed"


def test_successful_job_cleanup_error_needs_no_task_failure(g):
    verified = replace(g["job_value"], state=c.SnapshotState.VERIFIED,
                       verification_status=c.VerificationStatus.PASSED)
    pending = replace(verified, state=c.SnapshotState.CLEANUP_PENDING)
    cleanup_error = c.FailureRecord(category="cleanup", message="synthetic cleanup failure",
                                    cause_record_ref=g["record"](92))
    receipt = replace(g["cleanup"], status="pending", failures=[cleanup_error])
    assert pending.failure_record is None
    assert pending.verification_status is c.VerificationStatus.PASSED
    assert pending.cancel_requested is False
    assert receipt.job_ref == pending.ref
    assert receipt.original_outcome == "verified"
    assert receipt.failures == (cleanup_error,)
    assert verified.failure_record is None


def test_cleanup_errors_are_separate_from_original_task_failure(g):
    original = g["failure"]
    failed = replace(g["job_value"], state=c.SnapshotState.FAILED,
                     verification_status=c.VerificationStatus.FAILED, failure_record=original)
    pending = replace(failed, state=c.SnapshotState.CLEANUP_PENDING)
    cleanup_error = c.FailureRecord(category="cleanup", message="synthetic release failure",
                                    cause_record_ref=g["record"](93))
    receipt = replace(g["cleanup"], status="pending", original_outcome="failed",
                      failures=[cleanup_error])
    assert receipt.job_ref == pending.ref
    assert receipt.original_outcome == "failed"
    assert receipt.failures == (cleanup_error,)
    assert cleanup_error != original and cleanup_error is not original
    assert pending.failure_record is failed.failure_record is original
    assert original.category == "copy" and original.message == "injected failure"
    with pytest.raises(FrozenInstanceError):
        original.message = cleanup_error.message


@pytest.mark.parametrize("verification", [
    c.VerificationStatus.NOT_STARTED, c.VerificationStatus.FAILED, c.VerificationStatus.ABORTED,
])
def test_failed_job_requires_original_failure_record(g, verification):
    with pytest.raises(c.ContractError, match="FAILED requires a failure record"):
        replace(g["job_value"], state=c.SnapshotState.FAILED,
                verification_status=verification, failure_record=None)


@pytest.mark.parametrize("state", [
    c.SnapshotState.FAILED, c.SnapshotState.CLEANUP_PENDING, c.SnapshotState.CLEANED,
])
@pytest.mark.parametrize("invalid", ["failure", {}, False])
def test_failure_record_type_remains_strict_in_failure_and_cleanup(g, state, invalid):
    with pytest.raises(c.ContractError, match="failure_record must be FailureRecord"):
        replace(g["job_value"], state=state,
                verification_status=c.VerificationStatus.FAILED, failure_record=invalid)

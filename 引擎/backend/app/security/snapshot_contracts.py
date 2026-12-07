"""Pure B-0 snapshot values, NOT capabilities or a security implementation.

All references, receipts and observations are untrusted payloads until the future
host/Manager/Runner registries verify their origin, epoch and current lifecycle.
Constructing or comparing these dataclasses grants no access. No registry,
transition engine, filesystem I/O, Win32 binding or official O2 validation lives
here. Identity observations are neither atomic snapshots nor content proofs.
"""
from dataclasses import dataclass, field
from enum import Enum
import re
from typing import Literal
import unicodedata
from uuid import UUID


# Representation bounds, NOT tested Windows resource limits or policy defaults.
MAX_BUDGET = (1 << 63) - 1
UINT32_MAX = (1 << 32) - 1
UINT64_MAX = (1 << 64) - 1


class ContractError(ValueError):
    """Malformed or internally inconsistent value; not an authorization result."""


def _require(value, cls, name):
    if type(value) is not cls:
        raise ContractError(f"{name} must be {cls.__name__}")


def _integer(value, name, minimum=0, maximum=MAX_BUDGET):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ContractError(f"{name} must be an integer in [{minimum}, {maximum}]")
    return value


def _uuid(value, name):
    _require(value, UUID, name)
    if value.int == 0:
        raise ContractError(f"{name} must not be a nil UUID")


def _text(value, name):
    if (type(value) is not str or not value or len(value) > 4096
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF
                   for c in value)):
        raise ContractError(f"{name} must be nonempty bounded text")


def _choice(value, choices, name):
    if type(value) is not str or value not in choices:
        raise ContractError(f"Invalid {name}")


def _tuple_field(owner, name, cls):
    values = getattr(owner, name)
    if type(values) not in (tuple, list):
        raise ContractError(f"{name} must be a tuple or list")
    values = tuple(values)
    for value in values:
        _require(value, cls, name)
    object.__setattr__(owner, name, values)
    return values


def _same_manager(left, right):
    if (left.manager_id, left.manager_epoch) != (right.manager_id, right.manager_epoch):
        raise ContractError("Manager instance/epoch mismatch (not an authorization check)")


def validate_sha256(value: str) -> str:
    """Validate text only; never hash or read an artifact."""
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ContractError("SHA256 must contain exactly 64 lowercase hexadecimal characters")
    return value


def validate_relative_path(value: str) -> str:
    """Conservative lexical rules compatible with A2-1; no filesystem guarantee."""
    if type(value) is not str or not value or len(value) > 4096:
        raise ContractError("Expected a nonempty relative path of at most 4096 characters")
    if any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>\"|?*~'
           or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ContractError("Forbidden path character, ADS or alias")
    for part in value.split("/"):
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or len(part.encode("utf-16-le")) > 510):
            raise ContractError("Invalid path component")
        stem = part.split(".")[0].rstrip(" ").upper()
        if (stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or re.fullmatch(r"(?:COM|LPT)[0-9\u00b9\u00b2\u00b3]", stem)):
            raise ContractError("Windows reserved device name")
    return value


def validate_relative_paths(values: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Reject duplicates and conservative NFC/casefold prefix collisions.

    Names are returned unchanged. This comparison is intentionally stricter than
    some NTFS namespaces; it is NOT a model of Windows name resolution.
    """
    if type(values) not in (tuple, list):
        raise ContractError("Paths must be a tuple or list")
    result = tuple(validate_relative_path(value) for value in values)
    seen, prefixes = set(), {}
    for name in result:
        if name in seen:
            raise ContractError("Duplicate relative path")
        seen.add(name)
        parts = name.split("/")
        for count in range(1, len(parts) + 1):
            prefix = "/".join(parts[:count])
            key = unicodedata.normalize("NFC", prefix).casefold()
            if key in prefixes and prefixes[key] != prefix:
                raise ContractError("Normalized path collision")
            prefixes[key] = prefix
    return result


class SnapshotState(str, Enum):
    CREATING = "CREATING"
    SEALED = "SEALED"
    HASHING = "HASHING"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"
    CLEANUP_PENDING = "CLEANUP_PENDING"
    CLEANED = "CLEANED"


class SourceState(str, Enum):
    REGISTERED = "REGISTERED"
    FREEZING = "FREEZING"
    FROZEN = "FROZEN"
    FAILED = "FAILED"


class VerificationStatus(str, Enum):
    """Verification outcome only, never a resource-release acknowledgement.

    ABORTED means verification was cancelled, revoked or lost completion
    eligibility. Worker/I/O/resource convergence still needs independent proof.
    """
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    PASSED = "PASSED"
    FAILED = "FAILED"
    ABORTED = "ABORTED"


class LeaseStatus(str, Enum):
    HELD = "HELD"
    RELEASED = "RELEASED"


class EntryKind(str, Enum):
    FILE = "regular_file"
    DIRECTORY = "directory"


@dataclass(frozen=True, slots=True, kw_only=True)
class _ManagerScope:
    manager_id: UUID
    manager_epoch: UUID

    def __post_init__(self):
        _uuid(self.manager_id, "manager_id")
        _uuid(self.manager_epoch, "manager_epoch")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceRef(_ManagerScope):
    """Untrusted address of a future registered source capability."""
    source_id: UUID

    def __post_init__(self):
        _ManagerScope.__post_init__(self)
        _uuid(self.source_id, "source_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class FrozenSourceRef:
    source_ref: SourceRef
    freeze_id: UUID

    def __post_init__(self):
        _require(self.source_ref, SourceRef, "source_ref")
        _uuid(self.freeze_id, "freeze_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRef(_ManagerScope):
    job_id: UUID

    def __post_init__(self):
        _ManagerScope.__post_init__(self)
        _uuid(self.job_id, "job_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryRef:
    job_ref: JobRef
    entry_id: UUID
    approval_revision: int

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _uuid(self.entry_id, "entry_id")
        _integer(self.approval_revision, "approval_revision", 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class LeaseRef:
    job_ref: JobRef
    lease_id: UUID

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _uuid(self.lease_id, "lease_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerRef:
    job_ref: JobRef
    worker_id: UUID
    launch_id: UUID

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _uuid(self.worker_id, "worker_id")
        _uuid(self.launch_id, "launch_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordRef:
    """Opaque record address, not the resource, proof or issuing authority."""
    issuer_id: UUID
    issuer_epoch: UUID
    record_id: UUID

    def __post_init__(self):
        for name in ("issuer_id", "issuer_epoch", "record_id"):
            _uuid(getattr(self, name), name)


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryIdentity:
    """Observed native metadata; source and copy identities remain separate."""
    volume_serial_number: int
    file_id: bytes
    size_bytes: int
    file_type: EntryKind
    attributes: int
    link_count: int
    last_write_time_100ns: int

    def __post_init__(self):
        _integer(self.volume_serial_number, "volume_serial_number", maximum=UINT64_MAX)
        _require(self.file_id, bytes, "file_id")
        if len(self.file_id) != 16:
            raise ContractError("file_id must contain the original 16 bytes")
        _integer(self.size_bytes, "size_bytes")
        _require(self.file_type, EntryKind, "file_type")
        _integer(self.attributes, "attributes", maximum=UINT32_MAX)
        _integer(self.link_count, "link_count", 1, UINT32_MAX)
        _integer(self.last_write_time_100ns, "last_write_time_100ns", maximum=UINT64_MAX)
        # Microsoft file-attribute constants: DEVICE is reserved; NORMAL stands alone.
        if self.attributes & 0x40:
            raise ContractError("Device observations are not approved entries")
        if self.attributes & 0x80 and self.attributes != 0x80:
            raise ContractError("NORMAL must be the only file attribute")
        if self.attributes & 0x400:
            raise ContractError("Reparse observations are not approved entries")
        if bool(self.attributes & 0x10) != (self.file_type is EntryKind.DIRECTORY):
            raise ContractError("Attribute/type mismatch")
        if self.file_type is EntryKind.FILE and self.link_count != 1:
            raise ContractError("Hard-linked files are not approved entries")


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryObservation:
    relative_path: str
    identity: EntryIdentity

    def __post_init__(self):
        validate_relative_path(self.relative_path)
        _require(self.identity, EntryIdentity, "identity")

    @property
    def depth(self) -> int:
        """Root depth is zero; files use the containing directory's depth."""
        return len(self.relative_path.split("/")) - (self.identity.file_type is EntryKind.FILE)


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotEntry(EntryObservation):
    ref: EntryRef

    def __post_init__(self):
        EntryObservation.__post_init__(self)
        _require(self.ref, EntryRef, "ref")


def _entry_tree(entries):
    validate_relative_paths([entry.relative_path for entry in entries])
    by_path = {entry.relative_path: entry for entry in entries}
    for entry in entries:
        parts = entry.relative_path.split("/")
        for count in range(1, len(parts)):
            parent = by_path.get("/".join(parts[:count]))
            if parent is None or parent.identity.file_type is not EntryKind.DIRECTORY:
                raise ContractError("Every parent must be an explicit directory entry")


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportReceipt:
    """Payload only. HostImportManager must issue, register and verify it later."""
    issuer_id: UUID
    host_epoch: UUID
    import_session_id: UUID
    source_version_id: UUID
    import_revision: int
    managed_root_ref: RecordRef
    root_identity: EntryIdentity
    inventory_revision: int
    quiescence_record_ref: RecordRef
    issuance_sequence: int

    def __post_init__(self):
        for name in ("issuer_id", "host_epoch", "import_session_id", "source_version_id"):
            _uuid(getattr(self, name), name)
        for name in ("import_revision", "inventory_revision", "issuance_sequence"):
            _integer(getattr(self, name), name, 1)
        for name in ("managed_root_ref", "quiescence_record_ref"):
            record = getattr(self, name)
            _require(record, RecordRef, name)
            if (record.issuer_id, record.issuer_epoch) != (self.issuer_id, self.host_epoch):
                raise ContractError("Import record issuer/epoch mismatch")
        _require(self.root_identity, EntryIdentity, "root_identity")
        if self.root_identity.file_type is not EntryKind.DIRECTORY:
            raise ContractError("Import root must be a directory observation")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceVersion:
    ref: SourceRef
    receipt: ImportReceipt
    expected_entries: tuple[EntryObservation, ...]
    state: SourceState
    active_source_leases: int

    def __post_init__(self):
        _require(self.ref, SourceRef, "ref")
        _require(self.receipt, ImportReceipt, "receipt")
        _require(self.state, SourceState, "state")
        _integer(self.active_source_leases, "active_source_leases")
        if self.ref.source_id != self.receipt.source_version_id:
            raise ContractError("Source version mismatch")
        entries = _tuple_field(self, "expected_entries", EntryObservation)
        _entry_tree(entries)
        if any(e.identity.volume_serial_number != self.receipt.root_identity.volume_serial_number
               for e in entries):
            raise ContractError("Source observations must belong to the source volume")


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotPolicy:
    """Explicit requested limits, never proof of host approval.

    Counts/depth/byte limits may be zero: no such entries, no nesting, or only
    zero-byte content respectively. All other limits must be positive integers.
    Seconds are whole soft-deadline seconds, not hard wall-clock guarantees.
    No candidate values are installed by default. A future host must approve
    this exact value and bind that approval in its registry.
    """
    max_files: int
    max_subdirectories: int
    max_directory_depth: int
    max_input_bytes: int
    max_total_bytes: int
    max_open_handles: int
    max_concurrent_tasks: int
    enumeration_deadline_seconds: int
    copy_deadline_seconds: int
    copy_chunk_bytes: int
    parallel_files: Literal[1] = field(default=1, init=False)
    active_input_tokens: Literal[1] = field(default=1, init=False)
    active_output_tokens: Literal[1] = field(default=1, init=False)

    def __post_init__(self):
        for name in ("max_files", "max_subdirectories", "max_directory_depth",
                     "max_input_bytes", "max_total_bytes"):
            _integer(getattr(self, name), name)
        for name in ("max_open_handles", "max_concurrent_tasks", "enumeration_deadline_seconds",
                     "copy_deadline_seconds", "copy_chunk_bytes"):
            _integer(getattr(self, name), name, 1)
        if self.max_input_bytes > self.max_total_bytes:
            raise ContractError("max_input_bytes must not exceed max_total_bytes")


def required_handle_budget(*, max_files: int, max_subdirectories: int,
                           max_directory_depth: int, existing_handles: int,
                           policy_root_handles: int, root_handles: int,
                           other_handles: int) -> int:
    """Conservative B-0 formula; caller supplies H_existing, P, R and K.

    This neither reserves resources nor measures Windows capacity. No missing
    term is inferred. The adapter must actually meet the component bounds.
    """
    for name, value in (
        ("F", max_files), ("D", max_subdirectories), ("L", max_directory_depth),
        ("H_existing", existing_handles), ("P", policy_root_handles),
        ("R", root_handles), ("K", other_handles),
    ):
        _integer(value, name)
    total = (existing_handles + policy_root_handles + root_handles + other_handles
             + 2 * (max_subdirectories + 1) + max_files
             + 3 * (max_directory_depth + 1) + 4)
    return _integer(total, "required_handle_budget")


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovedInputSet:
    """Immutable descriptions, not file Tokens or a trusted approval by itself."""
    job_ref: JobRef
    source_ref: FrozenSourceRef
    revision: int
    entries: tuple[SnapshotEntry, ...]

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _require(self.source_ref, FrozenSourceRef, "source_ref")
        _same_manager(self.job_ref, self.source_ref.source_ref)
        _integer(self.revision, "revision", 1)
        entries = _tuple_field(self, "entries", SnapshotEntry)
        _entry_tree(entries)
        ids = set()
        for entry in entries:
            if entry.ref.job_ref != self.job_ref or entry.ref.approval_revision != self.revision:
                raise ContractError("Entry belongs to another job or approval revision")
            if entry.ref.entry_id in ids:
                raise ContractError("Duplicate EntryRef")
            ids.add(entry.ref.entry_id)
        _integer(self.total_bytes, "total_bytes")

    @property
    def allowed_files(self) -> frozenset[str]:
        return frozenset(e.relative_path for e in self.entries
                         if e.identity.file_type is EntryKind.FILE)

    @property
    def file_count(self) -> int:
        return len(self.allowed_files)

    @property
    def subdirectory_count(self) -> int:
        return len(self.entries) - self.file_count

    @property
    def total_bytes(self) -> int:
        return sum(e.identity.size_bytes for e in self.entries if e.identity.file_type is EntryKind.FILE)


@dataclass(frozen=True, slots=True, kw_only=True)
class CopyRecord:
    """A claimed successful byte comparison, not a live verification service."""
    entry_ref: EntryRef
    source_identity: EntryIdentity
    snapshot_identity: EntryIdentity
    size_bytes: int
    source_sha256: str
    snapshot_sha256: str

    def __post_init__(self):
        _require(self.entry_ref, EntryRef, "entry_ref")
        _integer(self.size_bytes, "size_bytes")
        for name in ("source_identity", "snapshot_identity"):
            identity = getattr(self, name)
            _require(identity, EntryIdentity, name)
            if identity.file_type is not EntryKind.FILE or identity.size_bytes != self.size_bytes:
                raise ContractError("Copy size/type mismatch")
        validate_sha256(self.source_sha256)
        validate_sha256(self.snapshot_sha256)
        if self.source_sha256 != self.snapshot_sha256:
            raise ContractError("Successful copy records require matching content digests")


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotInventory:
    """Internal (possibly partial) copy records, NOT the official O2 manifest."""
    approved_inputs: ApprovedInputSet
    revision: int
    copies: tuple[CopyRecord, ...]

    def __post_init__(self):
        _require(self.approved_inputs, ApprovedInputSet, "approved_inputs")
        _integer(self.revision, "revision")
        copies = _tuple_field(self, "copies", CopyRecord)
        entries = {e.ref: e for e in self.approved_inputs.entries}
        seen = set()
        for record in copies:
            entry = entries.get(record.entry_ref)
            if entry is None or entry.identity != record.source_identity:
                raise ContractError("Copy does not match the approved source observation")
            if record.entry_ref in seen:
                raise ContractError("Duplicate copy record")
            seen.add(record.entry_ref)

    @property
    def complete(self) -> bool:
        """Structural completeness only, not a sealed or trusted snapshot."""
        return len(self.copies) == self.approved_inputs.file_count


@dataclass(frozen=True, slots=True, kw_only=True)
class FailureRecord:
    category: str
    message: str
    cause_record_ref: RecordRef | None

    def __post_init__(self):
        _text(self.category, "category")
        _text(self.message, "message")
        if self.cause_record_ref is not None:
            _require(self.cause_record_ref, RecordRef, "cause_record_ref")


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotJob:
    """One immutable observation, not a history-aware transition.

    cancel_requested=True and PASSED are always incompatible, including cleanup
    states. Handling cancellation events after verification belongs to the future
    Manager; this value does not implement those events.

    FAILED requires failure_record. Other states may carry the original record.
    A failed job must retain it through CLEANUP_PENDING and CLEANED; the future
    Manager must verify that continuity across observations. This constructor
    checks only this value's types and combinations, not earlier observations.
    Successful jobs need no failure_record merely because cleanup fails.
    CleanupReceipt records cleanup errors separately, never replacing the
    original task failure. Cleanup progress does not imply task success.
    """
    ref: JobRef
    source_ref: FrozenSourceRef
    policy: SnapshotPolicy
    policy_approval_ref: RecordRef
    state: SnapshotState
    approved_inputs: ApprovedInputSet | None
    inventory_revision: int
    cancel_requested: bool
    verification_status: VerificationStatus
    failure_record: FailureRecord | None
    active_operation_ref: RecordRef | None
    budget_reservation_ref: RecordRef

    def __post_init__(self):
        for name, cls in (("ref", JobRef), ("source_ref", FrozenSourceRef),
                          ("policy", SnapshotPolicy), ("policy_approval_ref", RecordRef),
                          ("state", SnapshotState), ("cancel_requested", bool),
                          ("verification_status", VerificationStatus),
                          ("budget_reservation_ref", RecordRef)):
            _require(getattr(self, name), cls, name)
        _same_manager(self.ref, self.source_ref.source_ref)
        _integer(self.inventory_revision, "inventory_revision")
        if self.approved_inputs is not None:
            _require(self.approved_inputs, ApprovedInputSet, "approved_inputs")
            if (self.approved_inputs.job_ref != self.ref
                    or self.approved_inputs.source_ref != self.source_ref):
                raise ContractError("Job/input-set binding mismatch")
        for name, cls in (("failure_record", FailureRecord), ("active_operation_ref", RecordRef)):
            if getattr(self, name) is not None:
                _require(getattr(self, name), cls, name)
        if self.state is SnapshotState.FAILED and self.failure_record is None:
            raise ContractError("FAILED requires a failure record")
        # Update Job state and verification outcome together. This matrix is not
        # a transition engine or proof that Worker/I/O/resources have converged.
        allowed_verification = {
            SnapshotState.CREATING: (VerificationStatus.NOT_STARTED,),
            SnapshotState.SEALED: (VerificationStatus.NOT_STARTED,),
            SnapshotState.HASHING: (VerificationStatus.NOT_STARTED, VerificationStatus.IN_PROGRESS),
            SnapshotState.VERIFIED: (VerificationStatus.PASSED,),
            SnapshotState.FAILED: (VerificationStatus.NOT_STARTED, VerificationStatus.FAILED,
                                   VerificationStatus.ABORTED),
            SnapshotState.CLEANUP_PENDING: (VerificationStatus.NOT_STARTED, VerificationStatus.PASSED,
                                            VerificationStatus.FAILED, VerificationStatus.ABORTED),
            SnapshotState.CLEANED: (VerificationStatus.NOT_STARTED, VerificationStatus.PASSED,
                                    VerificationStatus.FAILED, VerificationStatus.ABORTED),
        }
        if self.verification_status not in allowed_verification[self.state]:
            raise ContractError("Job state and verification status are inconsistent")
        if self.cancel_requested and (self.state is SnapshotState.VERIFIED
                                      or self.verification_status is VerificationStatus.PASSED):
            raise ContractError("Cancellation cannot carry a successful verification")
        # No transition is performed; lifecycle authority belongs to the Manager.


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotLease:
    ref: LeaseRef
    worker_ref: WorkerRef
    deadline_monotonic_ns: int
    accept_results: bool
    resource_status: LeaseStatus

    def __post_init__(self):
        _require(self.ref, LeaseRef, "ref")
        _require(self.worker_ref, WorkerRef, "worker_ref")
        _integer(self.deadline_monotonic_ns, "deadline_monotonic_ns", 1)
        _require(self.accept_results, bool, "accept_results")
        _require(self.resource_status, LeaseStatus, "resource_status")
        if self.worker_ref.job_ref != self.ref.job_ref:
            raise ContractError("Lease/Worker job mismatch")
        if self.resource_status is LeaseStatus.RELEASED and self.accept_results:
            raise ContractError("A RELEASED lease cannot accept results")
        # RELEASED is a claim, not permission to release resources. No mutator.


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerCompletion:
    """Untrusted payload of a Runner observation, never proof from Worker JSON.

    Exit records must be resolved by the future Runner registry. There is no
    'trusted=True' field. Unknown/unconfirmed exits have no completion record.
    """
    runner_id: UUID
    runner_epoch: UUID
    lease_ref: LeaseRef
    worker_ref: WorkerRef
    process_tree_exit_record: RecordRef
    transport_exit_record: RecordRef
    exit_code: int
    cancel_requested: bool
    timed_out: bool
    result_bytes: bytes
    stderr_bytes: bytes
    output_limit_bytes: int
    observed_at_monotonic_ns: int

    def __post_init__(self):
        _uuid(self.runner_id, "runner_id")
        _uuid(self.runner_epoch, "runner_epoch")
        _require(self.lease_ref, LeaseRef, "lease_ref")
        _require(self.worker_ref, WorkerRef, "worker_ref")
        if self.worker_ref.job_ref != self.lease_ref.job_ref:
            raise ContractError("Completion job/lease/Worker mismatch")
        for name in ("process_tree_exit_record", "transport_exit_record"):
            record = getattr(self, name)
            _require(record, RecordRef, name)
            if (record.issuer_id, record.issuer_epoch) != (self.runner_id, self.runner_epoch):
                raise ContractError("Exit evidence issuer/epoch mismatch")
        _integer(self.exit_code, "exit_code", maximum=UINT32_MAX)
        _require(self.cancel_requested, bool, "cancel_requested")
        _require(self.timed_out, bool, "timed_out")
        _require(self.result_bytes, bytes, "result_bytes")
        _require(self.stderr_bytes, bytes, "stderr_bytes")
        _integer(self.output_limit_bytes, "output_limit_bytes")
        if len(self.result_bytes) + len(self.stderr_bytes) > self.output_limit_bytes:
            raise ContractError("Worker output exceeds its declared byte budget")
        _integer(self.observed_at_monotonic_ns, "observed_at_monotonic_ns")


@dataclass(frozen=True, slots=True, kw_only=True)
class VerificationReceipt:
    """Claimed result; future Manager validates origin, completion and lease.

    Scope labels describe claims, not implemented validators. In particular this
    module does not verify official hashes or manifests.
    """
    job_ref: JobRef
    inventory_revision: int
    completion: WorkerCompletion
    verified_scopes: tuple[str, ...]
    observed_at_monotonic_ns: int

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _integer(self.inventory_revision, "inventory_revision")
        _require(self.completion, WorkerCompletion, "completion")
        if self.completion.lease_ref.job_ref != self.job_ref:
            raise ContractError("Verification/completion job mismatch")
        if self.completion.cancel_requested or self.completion.timed_out or self.completion.exit_code != 0:
            raise ContractError("Cancelled, timed-out or failed completion cannot claim success")
        scopes = _tuple_field(self, "verified_scopes", str)
        supported = {"snapshot_integrity", "official_artifact_hash", "official_manifest"}
        if not scopes or len(set(scopes)) != len(scopes) or any(s not in supported for s in scopes):
            raise ContractError("Unknown, duplicate or empty verification scopes")
        _integer(self.observed_at_monotonic_ns, "observed_at_monotonic_ns")
        if self.observed_at_monotonic_ns < self.completion.observed_at_monotonic_ns:
            raise ContractError("Verification cannot precede observed completion")


@dataclass(frozen=True, slots=True, kw_only=True)
class CleanupReceipt:
    """Cleanup observations separate from the job's original failure.

    failures records cleanup-stage errors; it must not replace a failed job's
    original failure_record. original_outcome retains the task outcome category:
    status="cleaned" does not turn a failed task into a successful one.
    Cross-observation continuity and binding are future Manager obligations,
    not guarantees made by constructing this receipt.
    """
    job_ref: JobRef
    attempt: int
    status: Literal["cleaned", "pending"]
    original_outcome: Literal["verified", "failed"]
    remaining_resource_refs: tuple[RecordRef, ...]
    failures: tuple[FailureRecord, ...]
    observed_at_monotonic_ns: int

    def __post_init__(self):
        _require(self.job_ref, JobRef, "job_ref")
        _integer(self.attempt, "attempt", 1)
        _choice(self.status, ("cleaned", "pending"), "cleanup status")
        _choice(self.original_outcome, ("verified", "failed"), "original_outcome")
        resources = _tuple_field(self, "remaining_resource_refs", RecordRef)
        failures = _tuple_field(self, "failures", FailureRecord)
        if len(set(resources)) != len(resources):
            raise ContractError("Duplicate remaining resource")
        if self.status == "cleaned" and resources:
            raise ContractError("Cleaned receipt cannot retain resources")
        if self.status == "pending" and not resources and not failures:
            raise ContractError("Pending cleanup requires a recorded reason")
        _integer(self.observed_at_monotonic_ns, "observed_at_monotonic_ns")


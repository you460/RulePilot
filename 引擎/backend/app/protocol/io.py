"""Strict UTF-8 JSON codecs over bytes/binary streams; no filesystem paths.

Callers own opening authorized streams. A1 provides no arbitrary-path reader.
"""
import json
import math
from .official import contracts
from .errors import ProtocolError


def _native(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        if math.isfinite(value):
            return
        raise ValueError("Non-finite number")
    if type(value) is list:
        for item in value:
            _native(item)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("JSON object keys must be strings")
            _native(item)
        return
    raise ValueError("Only native JSON types are accepted; no coercion")


def loads(data, *, line=None):
    if not isinstance(data, bytes):
        raise ProtocolError("syntax", "Expected UTF-8 bytes", line=line)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ProtocolError("encoding", "Invalid UTF-8", line=line or data[:exc.start].count(b"\n") + 1) from exc
    try:
        row = contracts().strict_loads(text)
        _native(row)  # Also reject JSON exponent overflow (e.g. 1e999).
        return row
    except (ValueError, RecursionError) as exc:
        raise ProtocolError("syntax", str(exc), line=line) from exc


def dumps(row):
    try:
        _native(row)
        return json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("syntax", str(exc)) from exc


def _read_limited(stream, *, type_stage):
    """Only b"" means EOF; short reads are valid. Read at most limit + 1 bytes."""
    limit = contracts().MAX_FILE_BYTES
    data = bytearray()
    while True:
        chunk = stream.read(min(64 * 1024, limit + 1 - len(data)))
        if not isinstance(chunk, bytes):
            raise ProtocolError(type_stage, "Expected binary stream returning bytes")
        if len(chunk) > limit - len(data):
            raise ProtocolError("resource", "File exceeds official byte limit")
        if not chunk:
            return bytes(data)
        data.extend(chunk)


def read_json(stream, *, check=None):
    data = _read_limited(stream, type_stage="syntax")
    row = loads(data)
    if check:
        check(row, None)
    return row


def read_jsonl(stream, *, check):
    """Validate every nonblank physical line; fail fast with original line number.

    check(row, line) explicitly selects schema-only or schema+semantics validation.
    No partial list is returned on failure. Empty lines follow official behavior.
    """
    official = contracts()
    data = _read_limited(stream, type_stage="encoding")
    rows = []
    for line_number, raw in enumerate(data.split(b"\n"), 1):
        raw = raw.rstrip(b"\r")
        try:
            blank = not raw.decode("utf-8").strip()
        except UnicodeDecodeError as exc:
            raise ProtocolError("encoding", "Invalid UTF-8", line=line_number) from exc
        if blank:
            continue
        if len(raw) > official.MAX_LINE_BYTES:
            raise ProtocolError("resource", "Line exceeds official byte limit", line=line_number)
        if len(rows) >= official.MAX_RECORDS:
            raise ProtocolError("resource", "Too many records", line=line_number)
        row = loads(raw, line=line_number)
        check(row, line_number)
        rows.append(row)
    return rows


def write_json(stream, row, *, check=None):
    if check:
        check(row, None)
    data = dumps(row) + b"\n"
    if len(data) > contracts().MAX_FILE_BYTES:
        raise ProtocolError("resource", "File exceeds official byte limit")
    return stream.write(data)


def write_jsonl(stream, rows, *, check):
    official = contracts()
    chunks, size = [], 0
    for line, row in enumerate(rows, 1):
        if line > official.MAX_RECORDS:
            raise ProtocolError("resource", "Too many records", line=line)
        check(row, line)
        try:
            chunk = dumps(row)
        except ProtocolError as exc:
            raise ProtocolError(exc.stage, str(exc), line=line) from exc
        if len(chunk) > official.MAX_LINE_BYTES:
            raise ProtocolError("resource", "Line exceeds official byte limit", line=line)
        size += len(chunk) + 1
        if size > official.MAX_FILE_BYTES:
            raise ProtocolError("resource", "File exceeds official byte limit", line=line)
        chunks.append(chunk + b"\n")
    # Validate everything before touching the caller-owned stream.
    return stream.write(b"".join(chunks))

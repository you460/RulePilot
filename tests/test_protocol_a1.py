"""A1 synthetic contract fixtures only: no reference answers or rule decisions."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.protocol import official
from app.protocol.errors import ProtocolError
from app.protocol.io import loads, dumps, read_json, read_jsonl, write_json, write_jsonl
from app.protocol.validation import validate_schema, validate_semantics


def task():
    return dict(audit_unit_id="synthetic-unit", sample_id="synthetic-sample",
                rule_id="synthetic-rule", rule_version="test", review_date="2026-01-01",
                metadata={}, materials=[dict(material_id="m", role="test", relative_path="image.png",
                media_type="image/png", page_index=1)])


def prediction():
    t = task()
    return dict(audit_unit_id=t["audit_unit_id"], rule_id=t["rule_id"], rule_version=t["rule_version"],
                execution_status="error", label=None, applicability=None, reason_code="execution_error",
                reason="Synthetic failure record", evidence=[], artifact_version="fixture-v1",
                trace_id="synthetic-trace", latency_ms=0, cost_units=None, error_code="fixture_error")


def target():
    return dict(annotation_id="synthetic-target", audit_unit_id=task()["audit_unit_id"],
                material_id="m", page_index=1, target="synthetic text", value_type="string_or_null",
                normalization="unicode_nfkc_strip", bbox_format="normalized_xyxy")


def annotation():
    return {k: target()[k] for k in ("annotation_id", "audit_unit_id", "material_id", "page_index")} | dict(
        value=None, status="unreadable", label="ambiguous", bbox=[0, 0, 1, 1])


def check(row, line):
    validate_semantics("input", row, line=line)


class OfficialTests(unittest.TestCase):
    def test_pinned_original_hashes(self):
        record = json.loads((ROOT / "docs/a1-official-files.json").read_text(encoding="utf-8"))
        for name, digest in record["entries"].items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((Path(record["official_root"])/name).read_bytes()).hexdigest(), digest)

    def test_five_original_schemas(self):
        for name in official.SCHEMAS:
            with self.subTest(name=name):
                self.assertEqual(official.schema(name)["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_no_arbitrary_official_file_access(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError("must not read")):
            with self.assertRaises(ProtocolError):
                official._read_original("references/never-open.jsonl")

    def test_unknown_schema(self):
        with self.assertRaises(ProtocolError):
            official.schema("../references")

    def test_changed_official_bytes_rejected(self):
        with patch.object(Path, "read_bytes", return_value=b"changed"):
            with self.assertRaisesRegex(ProtocolError, "hash changed"):
                official._read_original(official.SCHEMAS["input"])


class ValidationTests(unittest.TestCase):
    def test_valid_input(self):
        validate_semantics("input", task())

    def test_missing_field(self):
        row=task(); del row["metadata"]
        with self.assertRaises(ProtocolError) as raised:
            validate_schema("input", row, line=4)
        self.assertEqual((raised.exception.stage, raised.exception.line), ("schema", 4))

    def test_wrong_type(self):
        row=task(); row["materials"]="not-array"
        with self.assertRaises(ProtocolError): validate_schema("input", row)

    def test_extra_field(self):
        row=prediction(); row["internal_error"]="must not leak"
        with self.assertRaises(ProtocolError): validate_schema("output", row)

    def test_bool_page_rejected(self):
        row=task(); row["materials"][0]["page_index"]=True
        with self.assertRaises(ProtocolError): validate_semantics("input", row)

    def test_float_page_semantic_rejection(self):
        row=task(); row["materials"][0]["page_index"]=1.0
        validate_schema("input", row)  # JSON Schema integer differs from strict Python type.
        with self.assertRaises(ProtocolError) as raised: validate_semantics("input", row)
        self.assertEqual(raised.exception.stage, "semantic")

    def test_input_not_mutated(self):
        row=task(); before=copy.deepcopy(row)
        validate_semantics("input", row)
        self.assertEqual(row, before)

    def test_error_output_valid(self):
        validate_semantics("output", prediction(), task=task(), expected_artifact_version="fixture-v1")

    def test_output_context_required(self):
        with self.assertRaises(ProtocolError) as raised: validate_semantics("output", prediction())
        self.assertEqual(raised.exception.stage,"context")

    def test_artifact_version_mismatch(self):
        with self.assertRaisesRegex(ProtocolError,"artifact_version_not_executed"):
            validate_semantics("output", prediction(), task=task(), expected_artifact_version="other")

    def test_wrong_unit(self):
        row=prediction(); row["audit_unit_id"]="other"
        with self.assertRaisesRegex(ProtocolError,"wrong_unit"):
            validate_semantics("output",row,task=task())

    def test_evidence_membership(self):
        row=prediction(); row["evidence"]=[dict(material_id="foreign",page_index=1,fact="synthetic")]
        with self.assertRaisesRegex(ProtocolError,"not_in_input"):
            validate_semantics("output",row,task=task())

    def test_reversed_bbox(self):
        row=prediction(); row["evidence"]=[dict(material_id="m",page_index=1,fact="synthetic",bbox=[1,0,0,1])]
        with self.assertRaisesRegex(ProtocolError,"invalid_bbox"):
            validate_semantics("output",row,task=task())

    def test_error_cannot_have_label(self):
        row=prediction(); row["label"]="ambiguous"
        with self.assertRaises(ProtocolError): validate_semantics("output",row,task=task())

    def test_annotation_original_function(self):
        validate_semantics("annotation",annotation(),target=target(),task=task())

    def test_annotation_unreadable_requires_null(self):
        row=annotation(); row["value"]="text"
        with self.assertRaisesRegex(ProtocolError,"unreadable_requires_null"):
            validate_semantics("annotation",row,target=target(),task=task())

    def test_annotation_gap_documented_not_overridden(self):
        row=annotation(); row.update(value=42,status="value")
        validate_semantics("annotation",row,target=target(),task=task())
        # Explicit upstream coverage gap, NOT a statement of compliant annotation output.

    def test_feedback_schema(self):
        row=dict(schema_version="1.3.1",feedback_id="synthetic",base_artifact_sha256="0"*64,items=[])
        validate_schema("feedback",row)
        row["schema_version"]="wrong"
        with self.assertRaises(ProtocolError): validate_schema("feedback",row)

    def test_no_invented_feedback_semantics(self):
        row=dict(schema_version="1.3.1",feedback_id="synthetic",base_artifact_sha256="0"*64,items=[])
        with self.assertRaisesRegex(ProtocolError,"No official semantic"):
            validate_semantics("feedback",row)


class JsonTests(unittest.TestCase):
    def test_unicode_roundtrip(self):
        self.assertEqual(loads(dumps({"text":"中文"})), {"text":"中文"})

    def test_duplicate_keys(self):
        with self.assertRaisesRegex(ProtocolError,"Duplicate"):
            loads(b'{"x":1,"x":2}')

    def test_nonfinite_and_overflow(self):
        for raw in (b'NaN',b'Infinity',b'-Infinity',b'1e999'):
            with self.subTest(raw=raw), self.assertRaises(ProtocolError): loads(raw)

    def test_invalid_utf8(self):
        with self.assertRaises(ProtocolError) as raised: loads(b'"\xff"')
        self.assertEqual(raised.exception.stage,"encoding")

    def test_invalid_json(self):
        with self.assertRaises(ProtocolError): loads(b'{')

    def test_bom_not_silently_removed(self):
        with self.assertRaises(ProtocolError): loads(b'\xef\xbb\xbf{}')

    def test_json_stream_roundtrip(self):
        stream=io.BytesIO(); write_json(stream,{"text":"中文"}); stream.seek(0)
        self.assertEqual(read_json(stream),{"text":"中文"})

    def test_native_types_only(self):
        for value in ({1:"x"},(1,2),float("nan")):
            with self.subTest(value=repr(value)), self.assertRaises(ProtocolError): dumps(value)

    def test_blank_crlf_and_line_numbers(self):
        data=b'\r\n'+dumps(task())+b'\r\n  \n'+dumps(task())+b'\n'
        seen=[]
        def checked(row,line):
            check(row,line); seen.append(line)
        self.assertEqual(len(read_jsonl(io.BytesIO(data),check=checked)),2)
        self.assertEqual(seen,[2,4])

    def test_jsonl_syntax_line(self):
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(dumps(task())+b'\n\n{'),check=check)
        self.assertEqual((raised.exception.stage,raised.exception.line),("syntax",3))

    def test_jsonl_schema_line(self):
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(b'\n{}'),check=check)
        self.assertEqual((raised.exception.stage,raised.exception.line),("schema",2))

    def test_jsonl_encoding_line(self):
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(b'\n\xff'),check=check)
        self.assertEqual((raised.exception.stage,raised.exception.line),("encoding",2))

    def test_jsonl_semantic_line(self):
        row=task(); row["audit_unit_id"]=" "
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(b'\n'+dumps(row)),check=check)
        self.assertEqual((raised.exception.stage,raised.exception.line),("semantic",2))

    def test_jsonl_write_roundtrip(self):
        stream=io.BytesIO(); write_jsonl(stream,[task(),task()],check=check); stream.seek(0)
        self.assertEqual(read_jsonl(stream,check=check),[task(),task()])

    def test_writer_validates_before_write(self):
        stream=io.BytesIO()
        with self.assertRaises(ProtocolError): write_jsonl(stream,[task(),{}],check=check)
        self.assertEqual(stream.getvalue(),b'')

    def test_empty_file(self):
        self.assertEqual(read_jsonl(io.BytesIO(b''),check=check),[])
        with self.assertRaises(ProtocolError): read_json(io.BytesIO(b''))

    def test_not_a_path_reader(self):
        with self.assertRaises(AttributeError): read_jsonl("references/never-open.jsonl",check=check)

    def test_stream_missing_file_error_propagates(self):
        class Missing:
            def read(self,*args): raise FileNotFoundError("missing approved input")
        with self.assertRaises(FileNotFoundError): read_jsonl(Missing(),check=check)

    def test_official_limits(self):
        c=official.contracts()
        self.assertEqual((c.MAX_FILE_BYTES,c.MAX_LINE_BYTES,c.MAX_RECORDS),(64*1024*1024,512*1024,100000))

    def test_line_limit(self):
        raw=b'"'+b'x'*official.contracts().MAX_LINE_BYTES+b'"'
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(raw),check=lambda row,line:None)
        self.assertEqual(raised.exception.line,1)

    def test_record_limit(self):
        raw=b'{}\n'*(official.contracts().MAX_RECORDS+1)
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(io.BytesIO(raw),check=lambda row,line:None)
        self.assertEqual(raised.exception.line,100001)

    def test_file_limit(self):
        class Oversized:
            def read(self,n): return b' ' * n
        with self.assertRaisesRegex(ProtocolError,"File exceeds"):
            read_jsonl(Oversized(),check=check)

    def test_writer_line_limit(self):
        with self.assertRaisesRegex(ProtocolError,"Line exceeds"):
            write_jsonl(io.BytesIO(),["x"*official.contracts().MAX_LINE_BYTES],check=lambda row,line:None)


class ShortReadTests(unittest.TestCase):
    class Stream:
        def __init__(self, data, chunk_size=1):
            self.data, self.offset, self.chunk_size = data, 0, chunk_size
            self.calls = 0

        def read(self, size):
            self.calls += 1
            chunk = self.data[self.offset:self.offset + min(size, self.chunk_size)]
            self.offset += len(chunk)
            return chunk

    def test_json_multiple_short_reads(self):
        stream = self.Stream(dumps({"text": "中文"}))
        self.assertEqual(read_json(stream), {"text": "中文"})
        self.assertGreater(stream.calls, 2)

    def test_jsonl_multiple_short_reads(self):
        data = b"\n" + dumps(task()) + b"\r\n\n" + dumps(task())
        seen = []
        def checked(row, line):
            check(row, line)
            seen.append(line)
        self.assertEqual(read_jsonl(self.Stream(data, 3), check=checked), [task(), task()])
        self.assertEqual(seen, [2, 4])

    def test_short_reads_over_limit(self):
        for reader in (read_json, lambda stream: read_jsonl(stream, check=check)):
            with self.subTest(reader=reader):
                stream = self.Stream(b" " * (official.contracts().MAX_FILE_BYTES + 2), 32768)
                with self.assertRaises(ProtocolError) as raised:
                    reader(stream)
                self.assertEqual(raised.exception.stage, "resource")
                self.assertEqual(stream.offset, official.contracts().MAX_FILE_BYTES + 1)

    def test_exact_limit_requires_eof_probe(self):
        # Lower only the in-memory limit for a cheap boundary test; no official file edits.
        for reader, expected in ((read_json, {}), (lambda s: read_jsonl(s, check=lambda r,l:None), [{}])):
            with self.subTest(reader=reader), patch.object(official.contracts(), "MAX_FILE_BYTES", 4):
                stream = self.Stream(b"{}  ", 2)
                self.assertEqual(reader(stream), expected)
                self.assertEqual(stream.calls, 3)

    def test_non_bytes_rejected_before_length(self):
        class NoLength:
            def __len__(self): raise AssertionError("length must not be inspected")
        for value in ("", "{}", None, bytearray(b"{}"), NoLength()):
            for reader, stage in ((read_json, "syntax"), (lambda s: read_jsonl(s, check=check), "encoding")):
                with self.subTest(value=type(value), stage=stage):
                    class Stream:
                        def read(self, size): return value
                    with self.assertRaises(ProtocolError) as raised: reader(Stream())
                    self.assertEqual(raised.exception.stage, stage)

    def test_non_bytes_after_valid_short_read(self):
        for reader in (read_json, lambda s: read_jsonl(s, check=check)):
            with self.subTest(reader=reader):
                chunks = iter([b"{}", None])
                class Stream:
                    def read(self, size): return next(chunks)
                with self.assertRaises(ProtocolError): reader(Stream())

    def test_short_read_preserves_error_line(self):
        data = dumps(task()) + b"\n\n{"
        with self.assertRaises(ProtocolError) as raised:
            read_jsonl(self.Stream(data, 2), check=check)
        self.assertEqual((raised.exception.stage, raised.exception.line), ("syntax", 3))

if __name__ == "__main__":
    unittest.main()

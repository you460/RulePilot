"""Manual API integration using in-process ASGI; no sockets or production database."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import sys
from threading import Event
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from test_b001 import fixture as b001_fixture
from app.main import app
from app.api.audits import get_service
from app.audit.extractors import ManualFactExtractor
from app.audit.models import CreateAudit, CreateRun
from app.audit.service import AuditService, ARTIFACT_VERSION
from app.audit.storage import AuditStore, DEFAULT_DATABASE
from app.protocol.validation import validate_semantics
from app.rules import b001


class _WaitSelector:
    """Timer/thread wakeups only; deliberately cannot perform socket I/O."""
    def __init__(self, wake):
        self.wake = wake
    def get_map(self):
        return {}
    def select(self, timeout=None):
        self.wake.wait(timeout)
        self.wake.clear()
        return []
    def close(self):
        pass
    def register(self, *args, **kwargs):
        raise AssertionError("socket I/O is forbidden in ASGI tests")
    unregister = register
    modify = register

class _OfflineLoop(asyncio.SelectorEventLoop):
    def __init__(self):
        self.wake = Event()
        super().__init__(_WaitSelector(self.wake))
    def _make_self_pipe(self):
        pass
    def _close_self_pipe(self):
        pass
    def _write_to_self(self):
        self.wake.set()

def request(method, path, body=None, raw=None, headers=()):
    async def call():
        sent = False
        messages = []
        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": data, "more_body": False}
            await asyncio.Future()
        async def send(message):
            messages.append(message)
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else b""
        scope = {"type":"http", "asgi":{"version":"3.0"}, "http_version":"1.1",
                 "method":method, "scheme":"http", "path":path, "raw_path":path.encode(),
                 "query_string":b"", "root_path":"", "server":("test",80), "client":("test",1),
                 "headers":[(b"host",b"test"),(b"content-type",b"application/json"),*headers]}
        await app(scope, receive, send)
        start = next(m for m in messages if m["type"] == "http.response.start")
        content = b"".join(m.get("body",b"") for m in messages if m["type"]=="http.response.body")
        return start["status"], json.loads(content) if content else None
    return asyncio.run(call(), loop_factory=_OfflineLoop)

@pytest.fixture
def service(tmp_path):
    service = AuditService(AuditStore(tmp_path / "test.sqlite3"))
    app.dependency_overrides[get_service] = lambda: service
    yield service
    app.dependency_overrides.pop(get_service, None)

def payload(version="3.0", key="create-1"):
    task, facts = b001_fixture(version)
    return {"request_key":key, "input_mode":"manual", "task":task, "facts":facts}

def create(body=None):
    status, result = request("POST","/api/audits",body or payload())
    assert status == 201, result
    return result

def run(aid, key="run-1"):
    return request("POST",f"/api/audits/{aid}/runs",{"request_key":key})

def table_counts(store):
    with store.connection() as conn:
        return [conn.execute("SELECT count(*) FROM " + table).fetchone()[0]
                for table in ("audits","runs","predictions","internal_reports")]

def test_create_list_detail_and_manual_mode(service):
    result = create()
    assert result["input_mode"] == "manual"
    assert result["rule_id"] == "B001" and result["rule_version"] == "3.0"
    assert result["audit_unit_id"] == "unit-synthetic"
    assert result["created_at"]
    assert request("GET","/api/audits")[1]["items"][0]["audit_id"] == result["audit_id"]
    assert request("GET","/api/audits/"+result["audit_id"])[1] == result
    assert table_counts(service.store) == [1,0,0,0]

@pytest.mark.parametrize("field,value,code",[
    ("rule_id","R001","unsupported_rule"),("rule_version","3.2","unsupported_rule_version")])
def test_unsupported_rule_before_engine(service,field,value,code):
    body = payload()
    body["task"][field] = value
    with patch.object(b001,"evaluate_b001",side_effect=AssertionError("must not execute")) as call:
        status, result = request("POST","/api/audits",body)
    assert (status,result["error"]["code"]) == (422,code)
    assert call.call_count == 0
    assert table_counts(service.store) == [0,0,0,0]

@pytest.mark.parametrize("bad",["structure","source","page","date","envelope"])
def test_bad_manual_input_never_executes(service,bad):
    body = payload()
    if bad == "structure": body["facts"]["labels"] = "wrong"
    elif bad == "source": body["facts"]["labels"][0]["sources"][0]["material_id"] = "foreign"
    elif bad == "page": body["facts"]["materials"][0]["source"]["page_index"] = 2
    elif bad == "date": body["task"]["review_date"] = "2027-02-30"
    else: del body["task"]["sample_id"]
    with patch.object(b001,"evaluate_b001",side_effect=AssertionError("must not execute")) as call:
        assert request("POST","/api/audits",body)[0] == 422
    assert call.call_count == 0 and table_counts(service.store) == [0,0,0,0]

@pytest.mark.parametrize("version,expected",[("3.0","pass"),("3.1","reject")])
def test_real_version_selection(service,version,expected):
    body = payload(version)
    body["facts"]["labels"][0].update(carrier="fixed_tag",attachment="attached",
        connection_visible=True,connection_source={"material_id":"pkg","page_index":1})
    aid = create(body)["audit_id"]
    with patch.object(b001,"evaluate_b001",wraps=b001.evaluate_b001) as call:
        status, result = run(aid)
    assert status == 201 and result["label"] == expected
    assert call.call_count == 1 and call.call_args.args[0]["rule_version"] == version
    assert result["prediction"]["rule_version"] == version

@pytest.mark.parametrize("expected",["pass","reject","ambiguous","error"])
def test_real_results_saved_and_official_valid(service,expected):
    body = payload()
    if expected == "reject": body["facts"]["labels"][0]["model"]["value"] = "WRONG"
    elif expected == "ambiguous":
        body["facts"]["labels"][0]["model"] = {"status":"unreadable","value":None}
    elif expected == "error": body["facts"]["materials"][0]["access"] = "error"
    aid = create(body)["audit_id"]
    status,result = run(aid)
    assert status == 201
    assert result["label"] == (None if expected=="error" else expected)
    assert result["execution_status"] == ("error" if expected=="error" else "completed")
    assert result["input_mode"] == "manual"
    assert result["artifact_version"] == ARTIFACT_VERSION
    assert result["artifact_origin"] == "internal_development_not_built"
    validate_semantics("output",result["prediction"],task=body["task"],
                       expected_artifact_version=ARTIFACT_VERSION)
    assert "internal_report" not in result["prediction"]
    assert "prediction" not in result["internal_report"]
    assert "findings" in result["internal_report"]
    assert request("GET","/api/runs/"+result["run_id"])[1] == result
    assert table_counts(service.store) == [1,1,1,1]

def test_engine_runtime_error_not_ambiguous(service):
    aid = create()["audit_id"]
    with patch.object(b001,"_decide",side_effect=RuntimeError("sensitive local path")):
        status,result = run(aid)
    assert status == 201 and result["label"] is None
    assert result["prediction"]["error_code"] == "rule_execution_error"
    assert "sensitive local path" not in json.dumps(result)

def test_creation_idempotency_and_payload_conflict(service):
    first = create()
    status,second = request("POST","/api/audits",payload())
    assert status == 200 and second == first
    body=payload();body["task"]["review_date"]="2027-06-16"
    assert request("POST","/api/audits",body)[0] == 409
    assert table_counts(service.store) == [1,0,0,0]

def test_run_idempotency_persists_after_restart(service):
    aid = create()["audit_id"]
    with patch.object(b001,"evaluate_b001",wraps=b001.evaluate_b001) as call:
        first = run(aid)
        app.dependency_overrides[get_service] = lambda: AuditService(AuditStore(service.store.path))
        second = run(aid)
        assert first[0] == 201 and second[0] == 200 and first[1] == second[1]
        assert call.call_count == 1
    assert request("GET","/api/audits/"+aid)[0] == 200
    assert request("GET","/api/runs/"+first[1]["run_id"])[1] == first[1]
    assert run(aid,"run-2")[0] == 201
    assert table_counts(service.store) == [1,2,2,2]

def test_concurrent_same_key_executes_once(service):
    aid = create()["audit_id"]
    entered,release,second_started = Event(),Event(),Event()
    original = b001.evaluate_b001
    def slow(*args,**kwargs):
        entered.set()
        assert release.wait(5)
        return original(*args,**kwargs)
    def second():
        second_started.set()
        return service.execute(aid,CreateRun(request_key="same"))
    with patch.object(b001,"evaluate_b001",side_effect=slow) as call:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(service.execute,aid,CreateRun(request_key="same"))
            try:
                assert entered.wait(5)
                other=pool.submit(second)
                assert second_started.wait(5)
            finally:
                release.set()
            one,two=first.result(),other.result()
        assert call.call_count == 1
        assert one[0] == two[0] and sorted([one[1],two[1]]) == [False,True]
    assert table_counts(service.store) == [1,1,1,1]

def test_transaction_failure_rolls_back_all_run_parts(service):
    aid=create()["audit_id"]
    with service.store.connection() as conn:
        conn.execute("""CREATE TRIGGER fail_report BEFORE INSERT ON internal_reports
                        BEGIN SELECT RAISE(ABORT,'synthetic write failure'); END""")
    status,result=run(aid)
    assert status == 503 and result["error"]["code"] == "storage_unavailable"
    assert "synthetic write failure" not in json.dumps(result)
    assert table_counts(service.store) == [1,0,0,0]
    with service.store.connection() as conn:
        conn.execute("DROP TRIGGER fail_report")
    assert run(aid)[0] == 201

@pytest.mark.parametrize("field,value",[("database_path","C:/private/test.db"),
                                       ("artifact_version","fake"),("input_mode","vision")])
def test_client_cannot_select_storage_or_mode(service,field,value):
    body=payload();body[field]=value
    status,result=request("POST","/api/audits",body)
    assert status==422 and "C:/private" not in json.dumps(result)
    assert table_counts(service.store)==[0,0,0,0]

def test_errors_do_not_expose_paths_or_tracebacks(service):
    with patch.object(service,"create",side_effect=sqlite3.OperationalError("C:/private/a.db secret")):
        status,result=request("POST","/api/audits",payload())
    assert status==503 and result=={"error":{"code":"storage_unavailable","message":"storage unavailable"}}
    with patch.object(service,"create",side_effect=RuntimeError("Traceback C:/private")):
        status,result=request("POST","/api/audits",payload())
    assert status==500 and result["error"]["code"]=="internal_execution_error"
    assert "private" not in json.dumps(result) and "Traceback" not in json.dumps(result)

def test_invalid_prediction_cannot_be_persisted(service):
    aid=create()["audit_id"]
    original=b001.evaluate_b001
    def invalid(*args,**kwargs):
        report=original(*args,**kwargs)
        return replace(report,prediction=dict(report.prediction,unapproved_field=True))
    with patch.object(b001,"evaluate_b001",side_effect=invalid):
        status,result=run(aid)
        assert status==500 and result["error"]["code"]=="invalid_engine_prediction"
    assert table_counts(service.store)==[1,0,0,0]

def test_json_duplicates_and_missing_request_key_rejected(service):
    assert request("POST","/api/audits",raw=b'{"task":{},"task":{}}')[0]==422
    body=payload();del body["request_key"]
    assert request("POST","/api/audits",body)[0]==422

def test_no_unknown_ids_or_sql_interpolation(service):
    assert request("GET","/api/audits/unknown")[0]==404
    assert request("GET","/api/runs/unknown")[0]==404
    assert run("unknown")[0]==404
    with pytest.raises(Exception) as exc:
        service.get_audit("' OR 1=1 --")
    assert getattr(exc.value,"code",None)=="audit_not_found"

def test_manual_extractor_preserves_facts_and_bbox(service):
    _,facts=b001_fixture()
    facts["labels"][0]["sources"][0]["bbox"]=[0.1,0.2,0.5,0.8]
    result=ManualFactExtractor().extract(facts)
    assert result.labels[0].sources[0].bbox==[0.1,0.2,0.5,0.8]
    assert result.certificates[0].sources[0].bbox is None
    assert ManualFactExtractor.input_mode=="manual"
    assert service.store.path != DEFAULT_DATABASE

def test_existing_health_and_openapi(service):
    assert request("GET","/api/health")==(
        200,{"status":"ok","service":"RulePilot API","version":"0.1.0"})
    status,schema=request("GET","/openapi.json")
    assert status==200
    assert "/api/audits/{audit_id}/runs" in schema["paths"]

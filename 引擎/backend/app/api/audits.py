"""Manual audit HTTP API; errors do not echo user data, paths or tracebacks."""
import sqlite3
from functools import lru_cache
from fastapi import APIRouter, Depends, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from app.protocol.io import loads
from app.protocol.errors import ProtocolError
from app.audit.models import CreateAudit, CreateRun, AuditDetail, AuditList, RunResult, ErrorResponse
from app.audit.service import AuditError, AuditService
from app.audit.storage import AuditStore

class SafeAuditRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        async def safe(request):
            try:
                if request.method == "POST":
                    body = await request.body()
                    if len(body) > 2 * 1024 * 1024:
                        raise AuditError("request_too_large", 413)
                    loads(body)  # Reject duplicate keys/non-finite JSON before HTTP parsing.
                return await handler(request)
            except AuditError as exc:
                code, status = exc.code, exc.status
            except RequestValidationError:
                code, status = "invalid_request", 422
            except ProtocolError as exc:
                code, status = ("protocol_unavailable", 503) if exc.stage == "source" else ("invalid_json_or_protocol", 422)
            except sqlite3.Error:
                code, status = "storage_unavailable", 503
            except Exception:
                code, status = "internal_execution_error", 500
            return JSONResponse(status_code=status, content={
                "error": {"code": code, "message": code.replace("_", " ")}})
        return safe

router = APIRouter(route_class=SafeAuditRoute, tags=["manual audits"],
                   responses={n: {"model": ErrorResponse} for n in (404,409,413,422,500,503)})

@lru_cache(maxsize=1)
def get_service():
    # Constructing the service does not open/create the production database.
    return AuditService(AuditStore())

@router.post("/audits", response_model=AuditDetail, status_code=201)
def create_audit(body: CreateAudit, response: Response, service=Depends(get_service)):
    result, created = service.create(body)
    response.status_code = 201 if created else 200
    return result

@router.get("/audits", response_model=AuditList)
def list_audits(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                service=Depends(get_service)):
    return AuditList(items=service.list_audits(limit, offset))

@router.get("/audits/{audit_id}", response_model=AuditDetail)
def get_audit(audit_id: str, service=Depends(get_service)):
    return service.get_audit(audit_id)

@router.post("/audits/{audit_id}/runs", response_model=RunResult, status_code=201)
def create_run(audit_id: str, body: CreateRun, response: Response, service=Depends(get_service)):
    result, created = service.execute(audit_id, body)
    response.status_code = 201 if created else 200
    return result

@router.get("/runs/{run_id}", response_model=RunResult)
def get_run(run_id: str, service=Depends(get_service)):
    return service.get_run(run_id)

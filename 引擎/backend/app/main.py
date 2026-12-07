from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.builds import router as builds_router
from app.api.rule_batches import router as rule_batches_router
from app.api.releases import router as releases_router
from app.api.plugin_batches import router as plugin_batches_router
from app.api.result_comparisons import router as comparisons_router
from app.api.health import router
from app.api.audits import router as audits_router

app = FastAPI(title="RulePilot API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")

app.include_router(audits_router, prefix="/api")

app.include_router(builds_router, prefix="/api")
app.include_router(rule_batches_router, prefix="/api")
app.include_router(releases_router, prefix="/api")

app.include_router(plugin_batches_router, prefix="/api")

app.include_router(comparisons_router, prefix="/api")

from app.api.image_review import router as image_review_router
app.include_router(image_review_router, prefix='/api')

from app.api.workspace_settings import router as workspace_router
app.include_router(workspace_router, prefix="/api")

from app.api.workbench_data import router as data_router
app.include_router(data_router, prefix="/api")

from app.api.public_evaluation import router as public_router
app.include_router(public_router, prefix="/api")

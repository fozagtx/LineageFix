import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters import DataHubLineageAdapter
from .collectors import collect_evidence
from .diff import classify_schema_diff
from .models import AnalyzeRequest, AnalyzeResponse, EvidenceCollection, EvidenceCollectionRequest
from .planner import arbitrate
from .readiness import check_readiness

app = FastAPI(title="LineageFix", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("LINEAGEFIX_FRONTEND_ORIGIN", "http://127.0.0.1:5173")],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/readiness")
def readiness():
    return check_readiness()


@app.post("/collect", response_model=EvidenceCollection)
def collect(request: EvidenceCollectionRequest) -> EvidenceCollection:
    ready = check_readiness()
    if not ready.dbt.ready:
        return EvidenceCollection(status="not_ready", detail=ready.dbt.detail)
    project_dir = Path(os.environ["LINEAGEFIX_DBT_PROJECT_DIR"])
    try:
        return collect_evidence(project_dir, request.dataset_urn, request.max_files)
    except (RuntimeError, ValueError) as exc:
        return EvidenceCollection(status="not_ready", detail=str(exc))


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    ready = check_readiness()
    if not ready.datahub.ready:
        return AnalyzeResponse(status="not_ready", diff=classify_schema_diff(request.before, request.after), detail=ready.datahub.detail)
    diff = classify_schema_diff(request.before, request.after)
    try:
        impact = DataHubLineageAdapter().downstream(request.before.dataset_urn, request.max_downstream_nodes)
    except RuntimeError as exc:
        return AnalyzeResponse(status="not_ready", diff=diff, detail=str(exc))
    return AnalyzeResponse(status="ready", diff=diff, impact=impact, repair=arbitrate(diff, impact, request.dbt_contracts, request.repository_usages))

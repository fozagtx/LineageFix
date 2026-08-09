import os
from pathlib import Path

from .models import DependencyReadiness, ReadinessResponse


def _check_datahub() -> DependencyReadiness:
    if not os.getenv("DATAHUB_GMS_URL") or not (os.getenv("DATAHUB_GMS_TOKEN") or os.getenv("DATAHUB_TOKEN")):
        return DependencyReadiness(ready=False, detail="DATAHUB_GMS_URL and DATAHUB_GMS_TOKEN are required")
    try:
        from datahub.sdk.main_client import DataHubClient  # noqa: F401
    except ImportError:
        return DependencyReadiness(ready=False, detail="acryl-datahub is not installed; install the datahub extra")
    return DependencyReadiness(ready=True, detail="DataHub dependency and credentials are configured")


def _check_dbt() -> DependencyReadiness:
    configured = os.getenv("LINEAGEFIX_DBT_PROJECT_DIR")
    if not configured:
        return DependencyReadiness(ready=False, detail="LINEAGEFIX_DBT_PROJECT_DIR is required for dbt evidence collection")
    project_dir = Path(configured)
    if not project_dir.is_dir():
        return DependencyReadiness(ready=False, detail=f"LINEAGEFIX_DBT_PROJECT_DIR is not a directory: {configured}")
    if not (project_dir / "dbt_project.yml").is_file():
        return DependencyReadiness(ready=False, detail=f"No dbt_project.yml found in {configured}")
    try:
        import yaml  # noqa: F401
    except ImportError:
        return DependencyReadiness(ready=False, detail="PyYAML is not installed; reinstall lineagefix-backend")
    return DependencyReadiness(ready=True, detail=f"dbt project is readable at {configured}")


def check_readiness() -> ReadinessResponse:
    datahub = _check_datahub()
    github = DependencyReadiness(
        ready=bool(os.getenv("GITHUB_TOKEN")),
        detail="GITHUB_TOKEN is configured" if os.getenv("GITHUB_TOKEN") else "GITHUB_TOKEN is required",
    )
    dbt = _check_dbt()
    return ReadinessResponse(
        status="ready" if datahub.ready and github.ready else "not_ready",
        datahub=datahub,
        github=github,
        dbt=dbt,
    )

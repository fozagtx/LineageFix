from fastapi.testclient import TestClient

from app.main import app
from app.readiness import check_readiness


def test_readiness_fails_without_credentials(monkeypatch):
    monkeypatch.delenv("DATAHUB_GMS_URL", raising=False)
    monkeypatch.delenv("DATAHUB_TOKEN", raising=False)
    monkeypatch.delenv("DATAHUB_GMS_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    result = check_readiness()
    assert result.status == "not_ready"
    assert not result.datahub.ready
    assert not result.github.ready


def test_analyze_honestly_returns_not_ready(monkeypatch):
    monkeypatch.delenv("DATAHUB_GMS_URL", raising=False)
    monkeypatch.delenv("DATAHUB_TOKEN", raising=False)
    monkeypatch.delenv("DATAHUB_GMS_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    response = TestClient(app).post("/analyze", json={
        "before": {"dataset_urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.test,PROD)", "columns": [{"name": "id", "data_type": "int"}]},
        "after": {"dataset_urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.test,PROD)", "columns": []},
    })
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["repair"] is None
    assert "DATAHUB_GMS_URL" in body["detail"]


def test_analyze_rejects_non_datahub_dataset_urn():
    response = TestClient(app).post("/analyze", json={
        "before": {"dataset_urn": "urn:test", "columns": []},
        "after": {"dataset_urn": "urn:test", "columns": []},
    })
    assert response.status_code == 422

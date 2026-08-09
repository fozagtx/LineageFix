from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
MODEL = "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.test,PROD)"


def payload():
    return {
        "before": {
            "dataset_urn": MODEL,
            "columns": [{"name": "legacy", "data_type": "string"}],
        },
        "after": {"dataset_urn": MODEL, "columns": []},
        "dbt_contracts": [
            {
                "model": MODEL,
                "column": "legacy",
                "expected_type": "string",
                "enforced": False,
            }
        ],
        "repository_usages": [
            {
                "file_path": "models/consumer.sql",
                "model": MODEL,
                "column": "legacy",
                "reference_count": 0,
            }
        ],
    }


def test_analyze_accepts_evidence_inputs_without_bypassing_readiness():
    response = client.post("/analyze", json=payload())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ready", "not_ready"}
    assert body["diff"]["changes"][0]["column"] == "legacy"
    if body["status"] == "not_ready":
        assert body["repair"] is None


def test_analyze_rejects_negative_repository_reference_count():
    request = payload()
    request["repository_usages"][0]["reference_count"] = -1
    response = client.post("/analyze", json=request)
    assert response.status_code == 422

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FIXTURE = Path(__file__).resolve().parents[2] / "examples" / "arbitration_fixture"
ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)"
client = TestClient(app)


def test_collect_reports_not_ready_without_a_configured_project(monkeypatch):
    monkeypatch.delenv("LINEAGEFIX_DBT_PROJECT_DIR", raising=False)
    response = client.post("/collect", json={"dataset_urn": ORDERS_URN})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["dbt_contracts"] == []
    assert body["repository_usages"] == []
    assert "LINEAGEFIX_DBT_PROJECT_DIR" in body["detail"]


def test_collect_reports_not_ready_for_a_directory_without_a_dbt_project(monkeypatch, tmp_path):
    monkeypatch.setenv("LINEAGEFIX_DBT_PROJECT_DIR", str(tmp_path))
    response = client.post("/collect", json={"dataset_urn": ORDERS_URN})
    assert response.json()["status"] == "not_ready"


def test_collect_returns_fixture_evidence(monkeypatch):
    monkeypatch.setenv("LINEAGEFIX_DBT_PROJECT_DIR", str(FIXTURE))
    response = client.post("/collect", json={"dataset_urn": ORDERS_URN})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "collected"
    assert body["dataset_name"] == "commerce.orders"
    assert len(body["dbt_contracts"]) == 3
    assert {fact["column"] for fact in body["repository_usages"]} == {
        "order_id",
        "customer_id",
        "order_total_cents",
    }


def test_collect_rejects_a_non_datahub_dataset_urn():
    assert client.post("/collect", json={"dataset_urn": "urn:test"}).status_code == 422


def test_collect_rejects_an_out_of_range_max_files():
    response = client.post("/collect", json={"dataset_urn": ORDERS_URN, "max_files": 0})
    assert response.status_code == 422


def test_collected_evidence_feeds_arbitration_without_bypassing_readiness(monkeypatch):
    """The collector output must be accepted verbatim by /analyze."""
    monkeypatch.setenv("LINEAGEFIX_DBT_PROJECT_DIR", str(FIXTURE))
    collected = client.post("/collect", json={"dataset_urn": ORDERS_URN}).json()
    columns = [
        {"name": "order_id", "data_type": "bigint", "nullable": False},
        {"name": "customer_id", "data_type": "bigint", "nullable": False},
        {"name": "order_total_cents", "data_type": "bigint", "nullable": False},
    ]
    response = client.post(
        "/analyze",
        json={
            "before": {"dataset_urn": ORDERS_URN, "columns": columns},
            "after": {"dataset_urn": ORDERS_URN, "columns": columns[:2]},
            "dbt_contracts": collected["dbt_contracts"],
            "repository_usages": collected["repository_usages"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["diff"]["changes"][0]["column"] == "order_total_cents"
    assert body["status"] in {"ready", "not_ready"}
    if body["status"] == "ready":
        # The fixture still selects the column, so removing it must not be safe.
        assert body["repair"]["decision"] in {"conflicted", "unsafe"}

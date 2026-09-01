from fastapi.testclient import TestClient

from bian_rag import api
from bian_rag.observability import RunStore
from tests.test_observability import make_result


def make_client(tmp_path) -> TestClient:
    api._pipeline._run_store = RunStore(tmp_path / "runs.jsonl")
    return TestClient(api.app)


def test_health():
    client = TestClient(api.app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_metrics_empty(tmp_path):
    client = make_client(tmp_path)
    resp = client.get("/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_runs"] == 0
    assert body["recent_runs"] == []


def test_metrics_reflects_recorded_runs(tmp_path):
    client = make_client(tmp_path)
    api._pipeline.run_store.record(make_result("a.yaml", confidence=0.9, needs_review=False))
    api._pipeline.run_store.record(make_result("b.yaml", confidence=0.5, needs_review=True))

    resp = client.get("/metrics")
    body = resp.json()
    assert body["total_runs"] == 2
    assert body["total_needs_review"] == 1
    assert body["by_service_domain"] == {"LoanProcessing": 2}


def test_runs_endpoint_returns_most_recent_first(tmp_path):
    client = make_client(tmp_path)
    api._pipeline.run_store.record(make_result("a.yaml", confidence=0.9, needs_review=False))
    api._pipeline.run_store.record(make_result("b.yaml", confidence=0.5, needs_review=True))

    resp = client.get("/runs")
    body = resp.json()
    assert [r["source"] for r in body["runs"]] == ["b.yaml", "a.yaml"]


def test_dashboard_serves_html(tmp_path):
    client = make_client(tmp_path)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "BIAN Agentic API Mapper" in resp.text
    assert "/metrics" in resp.text

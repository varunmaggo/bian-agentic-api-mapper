from bian_rag.models import BIANMapping, EndpointMapping, LegacyEndpoint, MappingResult
from bian_rag.observability import RunStore


def make_result(source: str, confidence: float, needs_review: bool, mapped: bool = True) -> MappingResult:
    endpoint = LegacyEndpoint(method="POST", path="/LEGACY", summary="Legacy op")
    mapping = (
        BIANMapping(
            service_domain="LoanProcessing",
            behavior_qualifier="Initiation",
            confidence=confidence,
            bian_path="/loan-processing/initiation",
            reasoning="test",
        )
        if mapped
        else None
    )
    em = EndpointMapping(endpoint=endpoint, mapping=mapping, needs_review=needs_review)
    return MappingResult(source=source, endpoint_mappings=[em])


def test_record_writes_jsonl(tmp_path):
    store = RunStore(tmp_path / "runs.jsonl")
    record = store.record(make_result("a.yaml", confidence=0.9, needs_review=False))

    assert record.total == 1
    assert record.mapped == 1
    assert record.needs_review == 0
    assert record.avg_confidence == 0.9
    assert (tmp_path / "runs.jsonl").exists()


def test_load_runs_round_trips(tmp_path):
    store = RunStore(tmp_path / "runs.jsonl")
    store.record(make_result("a.yaml", confidence=0.9, needs_review=False))
    store.record(make_result("b.yaml", confidence=0.5, needs_review=True))

    runs = store.load_runs()
    assert [r.source for r in runs] == ["a.yaml", "b.yaml"]
    assert runs[1].needs_review == 1


def test_summary_on_empty_store(tmp_path):
    store = RunStore(tmp_path / "missing.jsonl")
    summary = store.summary()

    assert summary["total_runs"] == 0
    assert summary["total_endpoints"] == 0
    assert summary["mapped_rate"] == 0.0
    assert summary["by_service_domain"] == {}
    assert summary["recent_runs"] == []
    assert summary["review_queue"] == []


def test_summary_aggregates_across_runs(tmp_path):
    store = RunStore(tmp_path / "runs.jsonl")
    store.record(make_result("a.yaml", confidence=0.9, needs_review=False))
    store.record(make_result("b.yaml", confidence=0.5, needs_review=True))

    summary = store.summary()

    assert summary["total_runs"] == 2
    assert summary["total_endpoints"] == 2
    assert summary["total_mapped"] == 2
    assert summary["total_needs_review"] == 1
    assert summary["mapped_rate"] == 1.0
    assert summary["avg_confidence"] == 0.7
    assert summary["by_service_domain"] == {"LoanProcessing": 2}
    assert summary["by_behavior_qualifier"] == {"Initiation": 2}
    assert len(summary["recent_runs"]) == 2
    # most recent run first
    assert summary["recent_runs"][0]["source"] == "b.yaml"
    assert len(summary["review_queue"]) == 1
    assert summary["review_queue"][0]["source"] == "b.yaml"


def test_summary_recent_limit(tmp_path):
    store = RunStore(tmp_path / "runs.jsonl")
    for i in range(5):
        store.record(make_result(f"{i}.yaml", confidence=0.8, needs_review=False))

    summary = store.summary(recent_limit=2)
    assert len(summary["recent_runs"]) == 2
    assert summary["recent_runs"][0]["source"] == "4.yaml"
    assert summary["recent_runs"][1]["source"] == "3.yaml"


def test_unmapped_endpoint_excluded_from_confidence_and_domains(tmp_path):
    store = RunStore(tmp_path / "runs.jsonl")
    store.record(make_result("a.yaml", confidence=0.0, needs_review=False, mapped=False))

    summary = store.summary()
    assert summary["total_mapped"] == 0
    assert summary["avg_confidence"] == 0.0
    assert summary["by_service_domain"] == {}

"""Observability: persist and summarize mapping pipeline runs for the dashboard."""

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from .models import MappingResult

logger = logging.getLogger("bian_rag.observability")

DEFAULT_RUNS_LOG = Path("output") / "runs.jsonl"


class EndpointSummary(BaseModel):
    """A single endpoint's outcome within a pipeline run."""

    method: str
    path: str
    mapped: bool
    service_domain: Optional[str] = None
    behavior_qualifier: Optional[str] = None
    bian_path: Optional[str] = None
    confidence: Optional[float] = None
    needs_review: bool = False


class RunRecord(BaseModel):
    """A summary of one pipeline run, as logged to the run store."""

    timestamp: datetime
    source: str
    total: int
    mapped: int
    needs_review: int
    avg_confidence: float
    endpoints: list[EndpointSummary] = Field(default_factory=list)


class RunStore:
    """Append-only JSONL log of pipeline runs, used to power the observability dashboard."""

    def __init__(self, path: Path | str = DEFAULT_RUNS_LOG):
        self.path = Path(path)

    def record(self, result: MappingResult) -> RunRecord:
        endpoints = []
        confidences = []
        needs_review = 0
        for em in result.endpoint_mappings:
            confidence = em.mapping.confidence if em.mapping else None
            if confidence is not None:
                confidences.append(confidence)
            if em.needs_review:
                needs_review += 1
            endpoints.append(
                EndpointSummary(
                    method=em.endpoint.method,
                    path=em.endpoint.path,
                    mapped=em.mapping is not None,
                    service_domain=em.mapping.service_domain if em.mapping else None,
                    behavior_qualifier=em.mapping.behavior_qualifier if em.mapping else None,
                    bian_path=em.mapping.bian_path if em.mapping else None,
                    confidence=confidence,
                    needs_review=em.needs_review,
                )
            )

        record = RunRecord(
            timestamp=datetime.now(timezone.utc),
            source=result.source,
            total=len(result.endpoint_mappings),
            mapped=result.mapped_count,
            needs_review=needs_review,
            avg_confidence=sum(confidences) / len(confidences) if confidences else 0.0,
            endpoints=endpoints,
        )
        self._append(record)
        return record

    def _append(self, record: RunRecord) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a") as f:
                f.write(record.model_dump_json() + "\n")
        except OSError:
            logger.warning("Could not persist run record to %s", self.path, exc_info=True)

    def load_runs(self) -> list[RunRecord]:
        if not self.path.exists():
            return []
        records = []
        for line in self.path.read_text().splitlines():
            line = line.strip()
            if line:
                records.append(RunRecord.model_validate_json(line))
        return records

    def summary(self, recent_limit: int = 20) -> dict:
        """Aggregate all logged runs into the data the dashboard renders."""
        runs = self.load_runs()

        by_service_domain: dict[str, int] = {}
        by_behavior_qualifier: dict[str, int] = {}
        review_queue = []
        total_endpoints = 0
        total_mapped = 0
        total_needs_review = 0
        confidences = []

        for run in runs:
            total_endpoints += run.total
            total_mapped += run.mapped
            total_needs_review += run.needs_review
            for ep in run.endpoints:
                if ep.confidence is not None:
                    confidences.append(ep.confidence)
                if ep.service_domain:
                    by_service_domain[ep.service_domain] = by_service_domain.get(ep.service_domain, 0) + 1
                if ep.behavior_qualifier:
                    by_behavior_qualifier[ep.behavior_qualifier] = (
                        by_behavior_qualifier.get(ep.behavior_qualifier, 0) + 1
                    )
                if ep.needs_review:
                    review_queue.append(
                        {
                            "timestamp": run.timestamp.isoformat(),
                            "source": run.source,
                            "endpoint": f"{ep.method} {ep.path}",
                            "bian_path": ep.bian_path,
                            "confidence": ep.confidence,
                        }
                    )

        recent_runs = [
            {
                "timestamp": run.timestamp.isoformat(),
                "source": run.source,
                "total": run.total,
                "mapped": run.mapped,
                "needs_review": run.needs_review,
                "avg_confidence": round(run.avg_confidence, 3),
            }
            for run in reversed(runs[-recent_limit:])
        ]

        return {
            "total_runs": len(runs),
            "total_endpoints": total_endpoints,
            "total_mapped": total_mapped,
            "total_needs_review": total_needs_review,
            "mapped_rate": round(total_mapped / total_endpoints, 3) if total_endpoints else 0.0,
            "avg_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
            "by_service_domain": by_service_domain,
            "by_behavior_qualifier": by_behavior_qualifier,
            "recent_runs": recent_runs,
            "review_queue": list(reversed(review_queue[-recent_limit:])),
        }

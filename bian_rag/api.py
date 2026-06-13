"""FastAPI REST interface.

Usage:
    uvicorn bian_rag.api:app --reload --port 8000
"""

import tempfile
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from .pipeline import MappingPipeline

app = FastAPI(
    title="BIAN Agentic API Mapper",
    description="Upload a legacy API contract and receive a BIAN-compliant OpenAPI 3.0 spec.",
    version="1.0.0",
)

_pipeline = MappingPipeline()

STATIC_DIR = Path(__file__).resolve().parent / "static"


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> dict:
    """Aggregate stats across all pipeline runs (CLI, API, Lambda) for the dashboard."""
    return _pipeline.run_store.summary()


@app.get("/runs")
def runs() -> dict:
    """Raw history of pipeline runs, most recent first."""
    return {"runs": [r.model_dump() for r in reversed(_pipeline.run_store.load_runs())]}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> str:
    """Single-pane-of-glass observability dashboard."""
    return (STATIC_DIR / "dashboard.html").read_text()


@app.post("/map")
async def map_contract(file: UploadFile) -> dict:
    suffix = Path(file.filename or "contract.yaml").suffix or ".yaml"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)

    try:
        result = _pipeline.run(tmp_path)
        if result.mapped_count == 0:
            raise HTTPException(status_code=422, detail="No endpoints could be mapped")
        spec = _pipeline.generator.generate(
            result.endpoint_mappings, title=Path(file.filename or "contract").stem
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "source": file.filename,
        "mapped": result.mapped_count,
        "total": len(result.endpoint_mappings),
        "mappings": [
            {
                "legacy": f"{em.endpoint.method} {em.endpoint.path}",
                "mapping": em.mapping.model_dump() if em.mapping else None,
                "needs_review": em.needs_review,
            }
            for em in result.endpoint_mappings
        ],
        "openapi_yaml": yaml.safe_dump(spec, sort_keys=False),
    }

"""End-to-end mapping pipeline: parse → retrieve → map → generate.

Usage:
    python -m bian_rag.pipeline --input data/samples/legacy_loan_api.yaml
"""

import argparse
import logging
import time
from pathlib import Path
from typing import Optional

from .config import settings
from .generator import BIANOpenAPIGenerator
from .mapper import BIANMapper
from .models import EndpointMapping, MappingResult
from .observability import RunStore
from .parser import LegacyAPIParser
from .retriever import BIANRetriever

logger = logging.getLogger("bian_rag")


class MappingPipeline:
    def __init__(
        self,
        parser: Optional[LegacyAPIParser] = None,
        retriever: Optional[BIANRetriever] = None,
        mapper: Optional[BIANMapper] = None,
        generator: Optional[BIANOpenAPIGenerator] = None,
        run_store: Optional[RunStore] = None,
    ):
        self.parser = parser or LegacyAPIParser()
        self._retriever = retriever
        self._mapper = mapper
        self.generator = generator or BIANOpenAPIGenerator()
        self._run_store = run_store

    @property
    def retriever(self) -> BIANRetriever:
        if self._retriever is None:
            self._retriever = BIANRetriever()
        return self._retriever

    @property
    def mapper(self) -> BIANMapper:
        if self._mapper is None:
            self._mapper = BIANMapper()
        return self._mapper

    @property
    def run_store(self) -> RunStore:
        if self._run_store is None:
            self._run_store = RunStore()
        return self._run_store

    def run(self, input_path: str | Path) -> MappingResult:
        input_path = Path(input_path)
        logger.info("Parsing legacy API contract: %s", input_path.name)
        endpoints = self.parser.parse(input_path)
        logger.info("Extracted %d endpoints", len(endpoints))

        result = MappingResult(source=str(input_path))
        for endpoint in endpoints:
            logger.info("")
            logger.info("Processing: %s %s", endpoint.method, endpoint.path)
            em = EndpointMapping(endpoint=endpoint)
            try:
                em.candidates = self.retriever.retrieve(endpoint)
                logger.info(
                    "Top candidates: %s",
                    ", ".join(f"{c.domain.name} ({c.score:.2f})" for c in em.candidates),
                )
                em.mapping = self.mapper.map_endpoint(endpoint, em.candidates)
                em.needs_review = em.mapping.confidence < settings.confidence_threshold
                logger.info(
                    "Mapped → %s / %s (confidence: %.2f)%s",
                    em.mapping.service_domain,
                    em.mapping.behavior_qualifier,
                    em.mapping.confidence,
                    " — flagged for review" if em.needs_review else "",
                )
                logger.info("BIAN path: %s", em.mapping.bian_path)
            except Exception:
                logger.exception("Failed to map %s %s", endpoint.method, endpoint.path)
            result.endpoint_mappings.append(em)

        self.run_store.record(result)
        return result

    def generate_spec(self, result: MappingResult, output_dir: str | Path = "output") -> Path:
        source = Path(result.source)
        spec = self.generator.generate(result.endpoint_mappings, title=source.stem)
        return self.generator.write(spec, Path(output_dir) / f"bian_{source.stem}.yaml")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")

    arg_parser = argparse.ArgumentParser(description="Map a legacy API contract to BIAN")
    arg_parser.add_argument("--input", required=True, help="Path to the legacy contract (YAML/JSON/PDF)")
    arg_parser.add_argument("--output-dir", default="output", help="Directory for the generated spec")
    args = arg_parser.parse_args()

    pipeline = MappingPipeline()
    start = time.monotonic()
    result = pipeline.run(args.input)
    elapsed = time.monotonic() - start

    logger.info("")
    if result.mapped_count == 0:
        logging.getLogger("bian_rag").error(
            "Mapped 0/%d endpoints — no spec generated", len(result.endpoint_mappings)
        )
        raise SystemExit(1)

    print(f"[SUCCESS] Mapped {result.mapped_count}/{len(result.endpoint_mappings)} endpoints in {elapsed:.1f}s")
    spec_path = pipeline.generate_spec(result, args.output_dir)
    print(f"[SUCCESS] OpenAPI spec saved to: {spec_path}")


if __name__ == "__main__":
    main()

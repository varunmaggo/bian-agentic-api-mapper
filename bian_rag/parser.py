"""Parse legacy API contracts (OpenAPI/Swagger YAML or JSON, plus PDF) into endpoints."""

import json
import re
from pathlib import Path
from typing import Any

import yaml

from .models import LegacyEndpoint

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}

# Matches lines like "POST /LOAN_APP_PROC - Process a loan application" in PDF text
_PDF_ENDPOINT_RE = re.compile(
    r"^\s*(GET|POST|PUT|PATCH|DELETE)\s+(/\S+)\s*[-:–]?\s*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)


class LegacyAPIParser:
    """Parses a legacy contract file and normalises it into LegacyEndpoint objects."""

    def parse(self, path: str | Path) -> list[LegacyEndpoint]:
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self._parse_pdf(path)
        if suffix == ".json":
            return self._parse_spec(json.loads(path.read_text()))
        # default: YAML (also handles JSON, which is valid YAML)
        return self._parse_spec(yaml.safe_load(path.read_text()))

    def _parse_spec(self, spec: dict[str, Any]) -> list[LegacyEndpoint]:
        if not isinstance(spec, dict) or "paths" not in spec:
            raise ValueError("Unsupported contract format: expected an OpenAPI/Swagger document with 'paths'")

        endpoints: list[LegacyEndpoint] = []
        for path, item in (spec.get("paths") or {}).items():
            if not isinstance(item, dict):
                continue
            shared_params = item.get("parameters", [])
            for method, op in item.items():
                if method.lower() not in HTTP_METHODS or not isinstance(op, dict):
                    continue
                endpoints.append(
                    LegacyEndpoint(
                        method=method.upper(),
                        path=path,
                        summary=op.get("summary", ""),
                        description=op.get("description", ""),
                        parameters=list(shared_params) + list(op.get("parameters", [])),
                        request_schema=self._request_schema(op),
                        response_schema=self._response_schema(op),
                    )
                )
        return endpoints

    @staticmethod
    def _request_schema(op: dict[str, Any]) -> dict[str, Any] | None:
        # OpenAPI 3.x
        body = op.get("requestBody", {})
        for media in (body.get("content") or {}).values():
            if "schema" in media:
                return media["schema"]
        # Swagger 2.0 body parameter
        for param in op.get("parameters", []):
            if isinstance(param, dict) and param.get("in") == "body":
                return param.get("schema")
        return None

    @staticmethod
    def _response_schema(op: dict[str, Any]) -> dict[str, Any] | None:
        responses = op.get("responses") or {}
        for status in ("200", "201", 200, 201, "default"):
            resp = responses.get(status)
            if not isinstance(resp, dict):
                continue
            if "schema" in resp:  # Swagger 2.0
                return resp["schema"]
            for media in (resp.get("content") or {}).values():  # OpenAPI 3.x
                if "schema" in media:
                    return media["schema"]
        return None

    def _parse_pdf(self, path: Path) -> list[LegacyEndpoint]:
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        endpoints = []
        for match in _PDF_ENDPOINT_RE.finditer(text):
            method, ep_path, summary = match.groups()
            endpoints.append(
                LegacyEndpoint(method=method.upper(), path=ep_path, summary=summary.strip())
            )
        return endpoints

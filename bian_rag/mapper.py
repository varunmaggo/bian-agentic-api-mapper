"""Map legacy endpoints to BIAN service domains using Claude on Amazon Bedrock."""

import json
import re
from typing import Any, Optional

from .config import settings
from .models import BIANCandidate, BIANMapping, LegacyEndpoint

SYSTEM_PROMPT = """You are an expert in the BIAN (Banking Industry Architecture Network) \
Service Landscape. You map legacy banking API endpoints to BIAN service domains and \
behavior qualifiers (Initiate, Retrieve, Update, Control, Exchange, Execute, Request, Notify).

Respond with ONLY a JSON object — no prose, no markdown fences — with these keys:
- "service_domain": the chosen BIAN service domain name (must be one of the candidates)
- "behavior_qualifier": one of Initiation, Retrieval, Update, Control, Exchange, Execution, Request, Notification
- "confidence": a float between 0 and 1
- "bian_path": a BIAN-style REST path in kebab-case, e.g. "/loan-processing/loan-application/{loanApplicationId}/initiation"
- "reasoning": one short sentence explaining the mapping"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


class BIANMapper:
    """Asks Claude (via Bedrock) to choose the best BIAN mapping among retrieved candidates."""

    def __init__(self, client: Optional[Any] = None, model_id: Optional[str] = None):
        if client is None:
            from anthropic import AnthropicBedrock

            client = AnthropicBedrock(aws_region=settings.aws_region)
        self._client = client
        self._model_id = model_id or settings.bedrock_model_id

    def map_endpoint(
        self, endpoint: LegacyEndpoint, candidates: list[BIANCandidate]
    ) -> BIANMapping:
        response = self._client.messages.create(
            model=self._model_id,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": self._build_prompt(endpoint, candidates)}],
        )
        text = next(
            (block.text for block in response.content if getattr(block, "type", "") == "text"),
            "",
        )
        return self._parse_mapping(text, endpoint, candidates)

    @staticmethod
    def _build_prompt(endpoint: LegacyEndpoint, candidates: list[BIANCandidate]) -> str:
        candidate_lines = "\n".join(
            f"- {c.domain.name} (similarity {c.score:.2f}): {c.domain.description}"
            for c in candidates
        )
        return (
            f"Legacy endpoint:\n"
            f"  {endpoint.method} {endpoint.path}\n"
            f"  Summary: {endpoint.summary or 'n/a'}\n"
            f"  Description: {endpoint.description or 'n/a'}\n"
            f"  Parameters: {json.dumps(endpoint.parameters) if endpoint.parameters else 'none'}\n\n"
            f"Candidate BIAN service domains:\n{candidate_lines}\n\n"
            f"Map this endpoint to the best candidate."
        )

    @staticmethod
    def _parse_mapping(
        text: str, endpoint: LegacyEndpoint, candidates: list[BIANCandidate]
    ) -> BIANMapping:
        match = _JSON_RE.search(text)
        if not match:
            raise ValueError(f"Claude returned no JSON mapping for {endpoint.method} {endpoint.path}: {text!r}")
        data = json.loads(match.group(0))
        data["confidence"] = max(0.0, min(1.0, float(data.get("confidence", 0.0))))
        if not data.get("bian_path"):
            data["bian_path"] = _default_bian_path(
                data.get("service_domain", ""), data.get("behavior_qualifier", "")
            )
        return BIANMapping(**data)


def _kebab(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower().replace(" ", "-")


def _default_bian_path(service_domain: str, behavior_qualifier: str) -> str:
    return f"/{_kebab(service_domain)}/{_kebab(behavior_qualifier)}"

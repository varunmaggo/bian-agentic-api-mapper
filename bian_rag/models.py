"""Pydantic data models shared across the pipeline."""

from typing import Any, Optional

from pydantic import BaseModel, Field


class LegacyEndpoint(BaseModel):
    """A single endpoint extracted from a legacy API contract."""

    method: str
    path: str
    summary: str = ""
    description: str = ""
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    request_schema: Optional[dict[str, Any]] = None
    response_schema: Optional[dict[str, Any]] = None

    def to_search_text(self) -> str:
        """Flatten the endpoint into text suitable for semantic search."""
        parts = [f"{self.method.upper()} {self.path}"]
        if self.summary:
            parts.append(self.summary)
        if self.description:
            parts.append(self.description)
        param_names = [p.get("name", "") for p in self.parameters if p.get("name")]
        if param_names:
            parts.append("parameters: " + ", ".join(param_names))
        return ". ".join(parts)


class BIANServiceDomain(BaseModel):
    """A BIAN Service Landscape service domain definition."""

    name: str
    description: str
    business_area: str = ""
    behavior_qualifiers: list[str] = Field(default_factory=list)
    example_operations: list[str] = Field(default_factory=list)

    def to_index_text(self) -> str:
        """Flatten the domain into text for embedding/indexing."""
        parts = [self.name, self.description]
        if self.business_area:
            parts.append(f"business area: {self.business_area}")
        if self.example_operations:
            parts.append("operations: " + ", ".join(self.example_operations))
        return ". ".join(parts)


class BIANCandidate(BaseModel):
    """A retrieval candidate: a service domain plus its similarity score."""

    domain: BIANServiceDomain
    score: float


class BIANMapping(BaseModel):
    """Claude's mapping decision for one legacy endpoint."""

    service_domain: str
    behavior_qualifier: str
    confidence: float = Field(ge=0.0, le=1.0)
    bian_path: str
    reasoning: str = ""


class EndpointMapping(BaseModel):
    """Pairs a legacy endpoint with its candidates and final mapping."""

    endpoint: LegacyEndpoint
    candidates: list[BIANCandidate] = Field(default_factory=list)
    mapping: Optional[BIANMapping] = None
    needs_review: bool = False


class MappingResult(BaseModel):
    """The result of mapping an entire legacy contract."""

    source: str
    endpoint_mappings: list[EndpointMapping] = Field(default_factory=list)

    @property
    def mapped_count(self) -> int:
        return sum(1 for em in self.endpoint_mappings if em.mapping is not None)

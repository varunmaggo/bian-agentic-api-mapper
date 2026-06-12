"""Semantic retrieval of BIAN service domain candidates from OpenSearch."""

from typing import Any, Optional

from .config import settings
from .embedder import BedrockEmbedder
from .models import BIANCandidate, BIANServiceDomain, LegacyEndpoint


class BIANRetriever:
    """k-NN search over the BIAN service domain index."""

    def __init__(self, client: Optional[Any] = None, embedder: Optional[BedrockEmbedder] = None):
        if client is None:
            from .indexer import build_opensearch_client

            client = build_opensearch_client()
        self._client = client
        self._embedder = embedder or BedrockEmbedder()

    def retrieve(self, endpoint: LegacyEndpoint, top_k: Optional[int] = None) -> list[BIANCandidate]:
        top_k = top_k or settings.top_k_candidates
        vector = self._embedder.embed(endpoint.to_search_text())
        response = self._client.search(
            index=settings.opensearch_index,
            body={
                "size": top_k,
                "query": {"knn": {"embedding": {"vector": vector, "k": top_k}}},
            },
        )
        candidates = []
        for hit in response["hits"]["hits"]:
            source = {k: v for k, v in hit["_source"].items() if k not in ("embedding", "index_text")}
            candidates.append(
                BIANCandidate(domain=BIANServiceDomain(**source), score=hit["_score"])
            )
        return candidates

"""Index BIAN service domain definitions into the OpenSearch vector index.

Usage:
    python -m bian_rag.indexer
"""

import json
import sys
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import boto3
from opensearchpy import AWSV4SignerAuth, OpenSearch, RequestsHttpConnection

from .config import settings
from .embedder import BedrockEmbedder
from .models import BIANServiceDomain

SERVICE_DOMAINS_PATH = Path(__file__).resolve().parent.parent / "data" / "bian" / "service_domains.json"

# Titan v1 embeddings are 1536-dimensional
EMBEDDING_DIMENSION = 1536

INDEX_BODY = {
    "settings": {"index": {"knn": True}},
    "mappings": {
        "properties": {
            "name": {"type": "keyword"},
            "description": {"type": "text"},
            "business_area": {"type": "keyword"},
            "behavior_qualifiers": {"type": "keyword"},
            "example_operations": {"type": "text"},
            "index_text": {"type": "text"},
            "embedding": {
                "type": "knn_vector",
                "dimension": EMBEDDING_DIMENSION,
            },
        }
    },
}


def build_opensearch_client() -> OpenSearch:
    """Build an OpenSearch client for a local, managed, or serverless endpoint."""
    parsed = urlparse(settings.opensearch_host)
    host = parsed.hostname or settings.opensearch_host
    use_ssl = parsed.scheme == "https"
    port = parsed.port or (443 if use_ssl else 9200)

    kwargs: dict[str, Any] = {
        "hosts": [{"host": host, "port": port}],
        "use_ssl": use_ssl,
        "verify_certs": use_ssl,
    }
    if host not in ("localhost", "127.0.0.1"):
        credentials = boto3.Session().get_credentials()
        service = "aoss" if settings.opensearch_type == "serverless" else "es"
        kwargs["http_auth"] = AWSV4SignerAuth(credentials, settings.aws_region, service)
        kwargs["connection_class"] = RequestsHttpConnection
    return OpenSearch(**kwargs)


def load_service_domains(path: Path = SERVICE_DOMAINS_PATH) -> list[BIANServiceDomain]:
    with open(path) as f:
        raw = json.load(f)
    return [BIANServiceDomain(**item) for item in raw]


def index_service_domains(
    client: Optional[OpenSearch] = None,
    embedder: Optional[BedrockEmbedder] = None,
    domains_path: Path = SERVICE_DOMAINS_PATH,
) -> int:
    """(Re)build the BIAN vector index and return the number of indexed domains."""
    client = client or build_opensearch_client()
    embedder = embedder or BedrockEmbedder()

    if client.indices.exists(index=settings.opensearch_index):
        client.indices.delete(index=settings.opensearch_index)
    client.indices.create(index=settings.opensearch_index, body=INDEX_BODY)

    domains = load_service_domains(domains_path)
    for i, domain in enumerate(domains):
        text = domain.to_index_text()
        doc = domain.model_dump()
        doc["index_text"] = text
        doc["embedding"] = embedder.embed(text)
        client.index(index=settings.opensearch_index, id=str(i), body=doc)

    client.indices.refresh(index=settings.opensearch_index)
    return len(domains)


def main() -> None:
    try:
        count = index_service_domains()
    except Exception as exc:  # surface a friendly message for misconfigured envs
        print(f"❌ Indexing failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(f"✅ Successfully indexed {count} BIAN service domains.")


if __name__ == "__main__":
    main()

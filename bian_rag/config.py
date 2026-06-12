"""Configuration loaded from environment variables (optionally via a .env file)."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    aws_region: str = field(
        default_factory=lambda: os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    )
    bedrock_model_id: str = field(
        default_factory=lambda: os.getenv(
            "BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0"
        )
    )
    bedrock_embed_model_id: str = field(
        default_factory=lambda: os.getenv(
            "BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v1"
        )
    )
    opensearch_host: str = field(
        default_factory=lambda: os.getenv("OPENSEARCH_HOST", "http://localhost:9200")
    )
    opensearch_index: str = field(
        default_factory=lambda: os.getenv("OPENSEARCH_INDEX", "bian-standards")
    )
    opensearch_type: str = field(
        default_factory=lambda: os.getenv("OPENSEARCH_TYPE", "managed")
    )
    s3_bucket: str = field(
        default_factory=lambda: os.getenv("S3_BUCKET", "bian-api-docs")
    )
    confidence_threshold: float = field(
        default_factory=lambda: float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))
    )
    top_k_candidates: int = field(
        default_factory=lambda: int(os.getenv("TOP_K_CANDIDATES", "3"))
    )


settings = Settings()

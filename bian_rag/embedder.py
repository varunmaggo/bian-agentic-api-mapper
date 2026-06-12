"""Text embeddings via Amazon Bedrock Titan."""

import json
from typing import Any, Optional

import boto3

from .config import settings


class BedrockEmbedder:
    """Generates dense vector embeddings using a Bedrock Titan embedding model."""

    def __init__(self, client: Optional[Any] = None, model_id: Optional[str] = None):
        self._client = client or boto3.client(
            "bedrock-runtime", region_name=settings.aws_region
        )
        self._model_id = model_id or settings.bedrock_embed_model_id

    def embed(self, text: str) -> list[float]:
        response = self._client.invoke_model(
            modelId=self._model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps({"inputText": text}),
        )
        payload = json.loads(response["body"].read())
        return payload["embedding"]

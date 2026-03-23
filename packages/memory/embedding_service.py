from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Protocol
from urllib import error, request

from packages.common.config import Settings


class EmbeddingService(Protocol):
    def embed_text(self, text: str) -> list[float]: ...


@dataclass
class DeterministicEmbeddingService:
    dimension: int = 32

    def embed_text(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        normalized = re.sub(r"[^a-z0-9]+", " ", text.lower())
        tokens = [token for token in normalized.split() if token]
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            for index in range(self.dimension):
                vector[index] += digest[index % len(digest)] / 255.0
        norm = sum(value * value for value in vector) ** 0.5
        if norm == 0:
            return vector
        return [round(value / norm, 6) for value in vector]


@dataclass
class AzureEmbeddingService:
    settings: Settings
    fallback: EmbeddingService

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.azure_openai_endpoint
            and self.settings.azure_openai_api_key
            and self.settings.azure_openai_embedding_deployment
        )

    def embed_text(self, text: str) -> list[float]:
        if not self.enabled:
            return self.fallback.embed_text(text)
        endpoint = self.settings.azure_openai_endpoint.rstrip("/")
        deployment = self.settings.azure_openai_embedding_deployment
        api_version = self.settings.azure_openai_api_version
        url = f"{endpoint}/openai/deployments/{deployment}/embeddings?api-version={api_version}"
        body = {
            "input": text,
            "model": self.settings.openai_embedding_model or "text-embedding-3-small",
        }
        req = request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "api-key": self.settings.azure_openai_api_key or "",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (error.URLError, TimeoutError, json.JSONDecodeError):
            return self.fallback.embed_text(text)
        try:
            embedding = payload["data"][0]["embedding"]
            if not isinstance(embedding, list) or not embedding:
                raise ValueError("invalid embedding payload")
            return [float(value) for value in embedding]
        except (KeyError, IndexError, TypeError, ValueError):
            return self.fallback.embed_text(text)

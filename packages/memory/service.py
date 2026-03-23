from __future__ import annotations

from dataclasses import dataclass
import re

from packages.memory.embedding_service import EmbeddingService
from packages.memory.vector_store import VectorStore


@dataclass
class VectorMemoryService:
    embedding_service: EmbeddingService
    vector_store: VectorStore
    top_k: int = 5

    def upsert_memory(self, item_id: str, text: str, payload: dict) -> None:
        vector = self.embedding_service.embed_text(text)
        enriched_payload = dict(payload)
        enriched_payload["_search_text"] = text
        self.vector_store.upsert(item_id=item_id, vector=vector, payload=enriched_payload)

    def search(self, query_text: str, limit: int | None = None, filters: dict | None = None) -> list[dict]:
        vector = self.embedding_service.embed_text(query_text)
        matches = self.vector_store.query(vector=vector, limit=limit or self.top_k, filters=filters)
        query_tokens = set(_tokens(query_text))
        reranked = sorted(
            matches,
            key=lambda match: (
                match.score + _token_overlap_score(query_tokens, set(_tokens(str(match.payload.get("_search_text", "")))))
            ),
            reverse=True,
        )
        return [
            {
                "item_id": match.item_id,
                "score": round(match.score, 6),
                "payload": {key: value for key, value in match.payload.items() if key != "_search_text"},
            }
            for match in reranked
        ]


def _tokens(text: str) -> list[str]:
    normalized = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return [token for token in normalized.split() if token]


def _token_overlap_score(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / max(len(left), 1)

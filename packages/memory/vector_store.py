from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt
from typing import Protocol


@dataclass
class VectorMatch:
    item_id: str
    score: float
    payload: dict


class VectorStore(Protocol):
    def upsert(self, item_id: str, vector: list[float], payload: dict) -> None: ...
    def query(self, vector: list[float], limit: int = 5, filters: dict | None = None) -> list[VectorMatch]: ...


@dataclass
class LocalVectorStore:
    items: dict[str, tuple[list[float], dict]] = field(default_factory=dict)

    def upsert(self, item_id: str, vector: list[float], payload: dict) -> None:
        self.items[item_id] = (list(vector), dict(payload))

    def query(self, vector: list[float], limit: int = 5, filters: dict | None = None) -> list[VectorMatch]:
        matches: list[VectorMatch] = []
        for item_id, (stored_vector, payload) in self.items.items():
            if filters and any(payload.get(key) != value for key, value in filters.items()):
                continue
            score = _cosine_similarity(vector, stored_vector)
            matches.append(VectorMatch(item_id=item_id, score=score, payload=dict(payload)))
        matches.sort(key=lambda item: item.score, reverse=True)
        return matches[:limit]


class PgvectorVectorStore:
    def __init__(self, dsn: str, dimension: int = 32, table_name: str = "vector_memory") -> None:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("psycopg is required for vector_backend=pgvector") from exc
        self.psycopg = psycopg
        self.dsn = dsn
        self.dimension = dimension
        self.table_name = table_name
        self._ensure_schema()

    def upsert(self, item_id: str, vector: list[float], payload: dict) -> None:
        sql = (
            f"INSERT INTO {self.table_name} (id, embedding, payload) VALUES (%s, %s::vector, %s::jsonb) "
            f"ON CONFLICT (id) DO UPDATE SET embedding = EXCLUDED.embedding, payload = EXCLUDED.payload"
        )
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (item_id, _pgvector_literal(vector), _json_dump(payload)))
            conn.commit()

    def query(self, vector: list[float], limit: int = 5, filters: dict | None = None) -> list[VectorMatch]:
        conditions = []
        values: list[object] = []
        if filters:
            for key, value in filters.items():
                conditions.append(f"payload->>%s = %s")
                values.extend([key, str(value)])
        where_clause = "" if not conditions else f"WHERE {' AND '.join(conditions)}"
        sql = (
            f"SELECT id, payload, 1 - (embedding <=> %s::vector) AS score "
            f"FROM {self.table_name} {where_clause} ORDER BY embedding <=> %s::vector LIMIT %s"
        )
        values = [_pgvector_literal(vector), *values, _pgvector_literal(vector), limit]
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, values)
                rows = cur.fetchall()
        return [
            VectorMatch(item_id=row[0], payload=row[1], score=float(row[2]))
            for row in rows
        ]

    def _ensure_schema(self) -> None:
        statements = [
            "CREATE EXTENSION IF NOT EXISTS vector",
            (
                f"CREATE TABLE IF NOT EXISTS {self.table_name} ("
                "id TEXT PRIMARY KEY, "
                f"embedding vector({self.dimension}) NOT NULL, "
                "payload JSONB NOT NULL, "
                "created_at TIMESTAMPTZ DEFAULT NOW()"
                ")"
            ),
            f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_embedding ON {self.table_name} USING ivfflat (embedding vector_cosine_ops)",
        ]
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                for statement in statements:
                    cur.execute(statement)
            conn.commit()


class QdrantVectorStore:
    def __init__(self, url: str, collection_name: str = "vector_memory", dimension: int = 32) -> None:
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.http.models import Distance, VectorParams
        except ImportError as exc:
            raise RuntimeError("qdrant-client is required for vector_backend=qdrant") from exc
        self.client = QdrantClient(url=url)
        self.collection_name = collection_name
        self.dimension = dimension
        existing = [item.name for item in self.client.get_collections().collections]
        if collection_name not in existing:
            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            )

    def upsert(self, item_id: str, vector: list[float], payload: dict) -> None:
        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                {
                    "id": item_id,
                    "vector": vector,
                    "payload": payload,
                }
            ],
        )

    def query(self, vector: list[float], limit: int = 5, filters: dict | None = None) -> list[VectorMatch]:
        qdrant_filter = None
        if filters:
            from qdrant_client.http.models import FieldCondition, Filter, MatchValue

            qdrant_filter = Filter(
                must=[
                    FieldCondition(key=key, match=MatchValue(value=value))
                    for key, value in filters.items()
                ]
            )
        rows = self.client.search(
            collection_name=self.collection_name,
            query_vector=vector,
            limit=limit,
            query_filter=qdrant_filter,
        )
        return [
            VectorMatch(item_id=str(row.id), score=float(row.score), payload=dict(row.payload or {}))
            for row in rows
        ]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = sqrt(sum(value * value for value in left))
    right_norm = sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def _pgvector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


def _json_dump(payload: dict) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False)

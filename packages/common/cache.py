from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol


class CacheStore(Protocol):
    def append_memory(self, site_id: str, memory: dict) -> None: ...
    def recent_memories(self, site_id: str, limit: int = 5) -> list[dict]: ...
    def append_replan_event(self, site_id: str, event: dict) -> None: ...
    def replan_count(self, site_id: str | None = None) -> int: ...


@dataclass
class LocalCacheStore:
    memory_by_site: dict[str, list[dict]] = field(default_factory=dict)
    replans_by_site: dict[str, list[dict]] = field(default_factory=dict)

    def append_memory(self, site_id: str, memory: dict) -> None:
        self.memory_by_site.setdefault(site_id, []).append(memory)

    def recent_memories(self, site_id: str, limit: int = 5) -> list[dict]:
        return list(self.memory_by_site.get(site_id, []))[-limit:]

    def append_replan_event(self, site_id: str, event: dict) -> None:
        self.replans_by_site.setdefault(site_id, []).append(event)

    def replan_count(self, site_id: str | None = None) -> int:
        if site_id is None:
            return sum(len(values) for values in self.replans_by_site.values())
        return len(self.replans_by_site.get(site_id, []))


class RedisCacheStore:
    def __init__(self, redis_url: str) -> None:
        try:
            from redis import Redis
        except ImportError as exc:
            raise RuntimeError("redis package is required for cache_backend=redis") from exc
        self.client = Redis.from_url(redis_url, decode_responses=True)

    def append_memory(self, site_id: str, memory: dict) -> None:
        self.client.rpush(f"memories:{site_id}", json.dumps(memory, ensure_ascii=False))

    def recent_memories(self, site_id: str, limit: int = 5) -> list[dict]:
        values = self.client.lrange(f"memories:{site_id}", max(0, -limit), -1)
        return [json.loads(value) for value in values]

    def append_replan_event(self, site_id: str, event: dict) -> None:
        self.client.rpush(f"replans:{site_id}", json.dumps(event, ensure_ascii=False))

    def replan_count(self, site_id: str | None = None) -> int:
        if site_id is not None:
            return int(self.client.llen(f"replans:{site_id}"))
        total = 0
        for key in self.client.scan_iter(match="replans:*"):
            total += int(self.client.llen(key))
        return total

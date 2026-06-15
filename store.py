"""Saved-search store: in-memory with optional JSON-file persistence."""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional


@dataclass
class SavedSearch:
    id: str
    name: str
    criteria: dict
    created_at: float = field(default_factory=time.time)
    last_seen_ids: list = field(default_factory=list)
    last_run: Optional[float] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["created_at_iso"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(self.created_at))
        return d


class SavedSearchStore:
    """Keyed by id. Persists to a JSON file when a path is provided."""

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self._items: Dict[str, SavedSearch] = {}
        self._load()

    def _load(self) -> None:
        if self.path and os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                for r in raw:
                    self._items[r["id"]] = SavedSearch(
                        id=r["id"], name=r["name"], criteria=r["criteria"],
                        created_at=r.get("created_at", time.time()),
                        last_seen_ids=r.get("last_seen_ids", []),
                        last_run=r.get("last_run"))
            except Exception:
                pass  # corrupt/missing -> start empty

    def _persist(self) -> None:
        if not self.path:
            return
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([s.__dict__ for s in self._items.values()], f, indent=2)
        except Exception:
            pass

    def create(self, name: str, criteria: dict) -> SavedSearch:
        sid = uuid.uuid4().hex[:8]
        s = SavedSearch(id=sid, name=name, criteria=criteria)
        self._items[sid] = s
        self._persist()
        return s

    def list(self) -> List[SavedSearch]:
        return sorted(self._items.values(), key=lambda s: s.created_at, reverse=True)

    def get(self, sid: str) -> Optional[SavedSearch]:
        return self._items.get(sid)

    def delete(self, sid: str) -> bool:
        existed = self._items.pop(sid, None) is not None
        if existed:
            self._persist()
        return existed

    def update_snapshot(self, sid: str, ids: list) -> None:
        s = self._items.get(sid)
        if s:
            s.last_seen_ids = list(ids)
            s.last_run = time.time()
            self._persist()

    def clear(self) -> None:
        self._items.clear()
        self._persist()

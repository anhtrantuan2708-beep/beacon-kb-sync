from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ArticleState:
    article_id: int
    slug: str
    title: str
    html_url: str
    updated_at: str
    sha256: str
    chunks: int
    remote_doc_name: str = ""
    last_synced_at: str = ""


class SyncManifest:
    """Tracks synced articles (SHA-256 + updated_at + remote vector doc ID) for delta runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.store_name: str = ""
        self.articles: dict[str, ArticleState] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.store_name = str(raw.get("store_name") or "")
        self.articles = {}
        for key, item in (raw.get("articles") or {}).items():
            self.articles[str(key)] = ArticleState(**item)

    def classify(self, article_id: int, sha256: str, updated_at: str) -> str:
        """Return 'added', 'updated', or 'skipped'."""
        existing = self.articles.get(str(article_id))
        if existing is None:
            return "added"
        if existing.sha256 != sha256 or existing.updated_at != updated_at:
            return "updated"
        return "skipped"

    def get_remote_doc(self, article_id: int) -> str:
        existing = self.articles.get(str(article_id))
        return existing.remote_doc_name if existing else ""

    def upsert(self, state: ArticleState) -> None:
        if not state.last_synced_at:
            state.last_synced_at = datetime.now(timezone.utc).isoformat()
        self.articles[str(state.article_id)] = state

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "store_name": self.store_name,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "article_count": len(self.articles),
            "articles": {k: asdict(v) for k, v in sorted(self.articles.items())},
        }
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

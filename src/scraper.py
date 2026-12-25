from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Iterable

import requests

from src.config import SEED_ARTICLE_IDS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RawArticle:
    id: int
    title: str
    html_url: str
    updated_at: str
    body_html: str


class ZendeskScraper:
    """Fetches public Help Center articles via the Zendesk v2 JSON API."""

    def __init__(
        self,
        base_url: str = "https://support.optisigns.com",
        locale: str = "en-us",
        timeout: int = 20,
        max_retries: int = 3,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.locale = locale
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": "beacon-kb-sync/1.0 (+python-requests)"})

    def _get_json(self, url: str, params: dict | None = None) -> dict:
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", attempt * 2))
                    logger.warning("Rate limited (429); sleeping %ss before retry", retry_after)
                    time.sleep(retry_after)
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as exc:
                last_err = exc
                logger.warning("Request failed (%s/%s): %s", attempt, self.max_retries, exc)
                if attempt < self.max_retries:
                    time.sleep(attempt * 1.5)
        raise RuntimeError(f"Failed GET {url}: {last_err}") from last_err

    def fetch_article_by_id(self, article_id: int) -> RawArticle | None:
        url = f"{self.base_url}/api/v2/help_center/{self.locale}/articles/{article_id}.json"
        try:
            payload = self._get_json(url)
        except RuntimeError as exc:
            logger.warning("Skipping seed article %s: %s", article_id, exc)
            return None
        art = payload.get("article") or {}
        if art.get("draft") or not art.get("body"):
            return None
        return RawArticle(
            id=int(art["id"]),
            title=str(art["title"]),
            html_url=str(art["html_url"]),
            updated_at=str(art.get("updated_at") or ""),
            body_html=str(art["body"]),
        )

    def fetch_articles(
        self,
        limit: int = 45,
        seed_ids: Iterable[int] = SEED_ARTICLE_IDS,
    ) -> list[RawArticle]:
        """Pull at least `limit` published articles, ensuring key seed articles are included."""
        collected: dict[int, RawArticle] = {}

        # 1. Fetch essential seed articles first (e.g., YouTube video guide)
        for aid in seed_ids:
            art = self.fetch_article_by_id(aid)
            if art:
                collected[art.id] = art

        # 2. Fetch newest/most recently updated articles via Zendesk pagination
        next_url: str | None = (
            f"{self.base_url}/api/v2/help_center/{self.locale}/articles.json"
            f"?per_page=50&sort_by=updated_at&sort_order=desc"
        )
        while next_url and len(collected) < limit:
            payload = self._get_json(next_url)
            for art in payload.get("articles") or []:
                if len(collected) >= limit:
                    break
                if art.get("draft") or not art.get("body"):
                    continue
                aid = int(art["id"])
                if aid in collected:
                    continue
                collected[aid] = RawArticle(
                    id=aid,
                    title=str(art["title"]),
                    html_url=str(art["html_url"]),
                    updated_at=str(art.get("updated_at") or ""),
                    body_html=str(art["body"]),
                )
            next_url = payload.get("next_page")

        logger.info("Fetched %d published articles from %s", len(collected), self.base_url)
        return list(collected.values())

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from src.chunker import chunk_markdown
from src.cleaner import build_article_markdown
from src.config import Settings, load_settings
from src.scraper import ZendeskScraper
from src.state import ArticleState, SyncManifest
from src.vector_store import GeminiVectorStore, UploadResult

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("beacon-kb-sync")


class VectorUploader(Protocol):
    store_name: str

    def ensure_store(self) -> str: ...

    def upload_markdown(
        self,
        file_path: Path,
        *,
        display_name: str,
        article_url: str,
        article_id: int,
        replace_doc_name: str = "",
    ) -> UploadResult: ...


class _DryRunUploader:
    """Offline uploader used when DRY_RUN=1 to validate scrape + delta without API calls."""

    def __init__(self, store_name: str = "fileSearchStores/dry-run-local") -> None:
        self.store_name = store_name

    def ensure_store(self) -> str:
        return self.store_name

    def upload_markdown(
        self,
        file_path: Path,
        *,
        display_name: str,
        article_url: str,
        article_id: int,
        replace_doc_name: str = "",
    ) -> UploadResult:
        return UploadResult(
            remote_doc_name=f"{self.store_name}/documents/dry-{article_id}",
            display_name=display_name,
        )


@dataclass
class RunSummary:
    timestamp_utc: str
    dry_run: bool
    store_name: str
    scraped_articles: int
    added: int
    updated: int
    skipped: int
    files_uploaded_this_run: int
    chunks_embedded_this_run: int
    total_files_indexed: int
    total_chunks_indexed: int


def run_sync(
    settings: Settings,
    *,
    scraper: ZendeskScraper | None = None,
    uploader: VectorUploader | None = None,
) -> RunSummary:
    settings.articles_dir.mkdir(parents=True, exist_ok=True)
    manifest = SyncManifest(settings.state_file)
    active_scraper = scraper or ZendeskScraper(base_url=settings.base_url, locale=settings.locale)

    if uploader is not None:
        active_uploader = uploader
    elif settings.dry_run:
        logger.info("DRY_RUN=1 enabled: skipping remote Gemini API calls")
        active_uploader = _DryRunUploader(store_name=manifest.store_name or "fileSearchStores/dry-run-local")
    else:
        if not settings.api_key:
            raise SystemExit(
                "ERROR: Missing API_KEY (or GEMINI_API_KEY). Set it in .env or pass `-e API_KEY=...` to Docker."
            )
        active_uploader = GeminiVectorStore(
            api_key=settings.api_key,
            store_name=settings.store_name or manifest.store_name,
            store_display_name=settings.store_display_name,
            embedding_model=settings.embedding_model,
            chunk_max_tokens=settings.chunk_max_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )

    store_name = active_uploader.ensure_store()
    manifest.store_name = store_name

    raw_articles = active_scraper.fetch_articles(limit=settings.max_articles)
    added = updated = skipped = 0
    files_uploaded = chunks_uploaded = 0

    for art in raw_articles:
        slug, md_content, sha256 = build_article_markdown(
            article_id=art.id,
            title=art.title,
            html_url=art.html_url,
            updated_at=art.updated_at,
            body_html=art.body_html,
            base_url=settings.base_url,
        )
        md_path = settings.articles_dir / f"{slug}.md"
        md_path.write_text(md_content, encoding="utf-8")

        status = manifest.classify(art.id, sha256, art.updated_at)
        if status == "skipped":
            skipped += 1
            continue

        chunks = chunk_markdown(
            md_content,
            max_tokens=settings.chunk_max_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        )
        replace_doc = manifest.get_remote_doc(art.id) if status == "updated" else ""
        upload_res = active_uploader.upload_markdown(
            md_path,
            display_name=f"{slug}.md",
            article_url=art.html_url,
            article_id=art.id,
            replace_doc_name=replace_doc,
        )

        manifest.upsert(
            ArticleState(
                article_id=art.id,
                slug=slug,
                title=art.title,
                html_url=art.html_url,
                updated_at=art.updated_at,
                sha256=sha256,
                chunks=len(chunks),
                remote_doc_name=upload_res.remote_doc_name,
            )
        )
        manifest.save()
        files_uploaded += 1
        chunks_uploaded += len(chunks)
        if status == "added":
            added += 1
        else:
            updated += 1
        logger.info("[%s] %s.md (%d chunks) -> %s", status.upper(), slug, len(chunks), upload_res.remote_doc_name)

    manifest.save()

    total_chunks = sum(a.chunks for a in manifest.articles.values())
    summary = RunSummary(
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        dry_run=settings.dry_run,
        store_name=store_name,
        scraped_articles=len(raw_articles),
        added=added,
        updated=updated,
        skipped=skipped,
        files_uploaded_this_run=files_uploaded,
        chunks_embedded_this_run=chunks_uploaded,
        total_files_indexed=len(manifest.articles),
        total_chunks_indexed=total_chunks,
    )

    settings.report_file.parent.mkdir(parents=True, exist_ok=True)
    settings.report_file.write_text(json.dumps(asdict(summary), indent=2) + "\n", encoding="utf-8")

    logger.info(
        "SYNC COMPLETE | added=%d updated=%d skipped=%d | uploaded_files=%d uploaded_chunks=%d | total_files=%d total_chunks=%d | store=%s",
        summary.added,
        summary.updated,
        summary.skipped,
        summary.files_uploaded_this_run,
        summary.chunks_embedded_this_run,
        summary.total_files_indexed,
        summary.total_chunks_indexed,
        summary.store_name,
    )
    return summary


def main() -> int:
    settings = load_settings()
    run_sync(settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())

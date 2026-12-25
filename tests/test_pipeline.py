from pathlib import Path

from main import run_sync
from src.config import Settings
from src.scraper import RawArticle
from src.vector_store import UploadResult


class _FakeScraper:
    def __init__(self, articles: list[RawArticle]) -> None:
        self._articles = articles

    def fetch_articles(self, limit: int = 45) -> list[RawArticle]:
        return self._articles[:limit]


class _FakeUploader:
    def __init__(self) -> None:
        self.store_name = "fileSearchStores/mock-store"
        self.calls: list[dict] = []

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
        self.calls.append(
            {
                "file": file_path.name,
                "display_name": display_name,
                "article_url": article_url,
                "article_id": article_id,
                "replace_doc_name": replace_doc_name,
            }
        )
        return UploadResult(
            remote_doc_name=f"{self.store_name}/documents/doc-{article_id}-{len(self.calls)}",
            display_name=display_name,
        )


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        api_key="test-key",
        base_url="https://support.optisigns.com",
        locale="en-us",
        max_articles=10,
        store_name="",
        store_display_name="test-store",
        embedding_model="models/gemini-embedding-001",
        chat_model="gemini-4-hydrogen",
        chunk_max_tokens=400,
        chunk_overlap_tokens=40,
        articles_dir=tmp_path / "articles",
        state_file=tmp_path / "state" / "manifest.json",
        report_file=tmp_path / "state" / "report.json",
        dry_run=False,
    )


def test_delta_sync_adds_skips_and_updates_only_changed_articles(tmp_path: Path):
    settings = _make_settings(tmp_path)
    uploader = _FakeUploader()

    art1 = RawArticle(
        id=1,
        title="How to Use YouTube",
        html_url="https://support.optisigns.com/hc/en-us/articles/1",
        updated_at="2026-12-01T00:00:00Z",
        body_html="<h2>Step 1</h2><p>Add the YouTube app.</p>",
    )
    art2 = RawArticle(
        id=2,
        title="Getting Started",
        html_url="https://support.optisigns.com/hc/en-us/articles/2",
        updated_at="2026-12-01T00:00:00Z",
        body_html="<h2>Pair Screen</h2><p>Enter pairing code.</p>",
    )

    # Run 1: both added
    s1 = run_sync(settings, scraper=_FakeScraper([art1, art2]), uploader=uploader)
    assert (s1.added, s1.updated, s1.skipped) == (2, 0, 0)
    assert s1.files_uploaded_this_run == 2
    assert s1.chunks_embedded_this_run >= 2

    # Run 2: identical content -> both skipped, 0 API uploads
    s2 = run_sync(settings, scraper=_FakeScraper([art1, art2]), uploader=uploader)
    assert (s2.added, s2.updated, s2.skipped) == (0, 0, 2)
    assert s2.files_uploaded_this_run == 0
    assert len(uploader.calls) == 2

    # Run 3: art1 updated, art2 unchanged -> only art1 re-uploaded with replace_doc_name
    art1_v2 = RawArticle(
        id=1,
        title="How to Use YouTube",
        html_url="https://support.optisigns.com/hc/en-us/articles/1",
        updated_at="2026-12-23T00:00:00Z",
        body_html="<h2>Step 1</h2><p>Add the YouTube app or Shorts link.</p>",
    )
    s3 = run_sync(settings, scraper=_FakeScraper([art1_v2, art2]), uploader=uploader)
    assert (s3.added, s3.updated, s3.skipped) == (0, 1, 1)
    assert len(uploader.calls) == 3
    assert uploader.calls[-1]["article_id"] == 1
    assert uploader.calls[-1]["replace_doc_name"] == "fileSearchStores/mock-store/documents/doc-1-1"

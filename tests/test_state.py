from pathlib import Path

from src.state import ArticleState, SyncManifest


def test_manifest_classifies_added_skipped_and_updated(tmp_path: Path):
    manifest_path = tmp_path / "manifest.json"
    manifest = SyncManifest(manifest_path)

    assert manifest.classify(101, "hash-a", "2026-12-01T00:00:00Z") == "added"

    manifest.store_name = "fileSearchStores/test-1"
    manifest.upsert(
        ArticleState(
            article_id=101,
            slug="youtube-guide",
            title="YouTube Guide",
            html_url="https://support.optisigns.com/hc/en-us/articles/101",
            updated_at="2026-12-01T00:00:00Z",
            sha256="hash-a",
            chunks=3,
            remote_doc_name="fileSearchStores/test-1/documents/doc-1",
        )
    )
    manifest.save()

    reloaded = SyncManifest(manifest_path)
    assert reloaded.store_name == "fileSearchStores/test-1"
    assert reloaded.classify(101, "hash-a", "2026-12-01T00:00:00Z") == "skipped"
    assert reloaded.classify(101, "hash-b", "2026-12-01T00:00:00Z") == "updated"
    assert reloaded.classify(101, "hash-a", "2026-12-02T00:00:00Z") == "updated"
    assert reloaded.get_remote_doc(101) == "fileSearchStores/test-1/documents/doc-1"

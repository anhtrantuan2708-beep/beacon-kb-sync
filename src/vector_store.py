from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from google import genai

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadResult:
    remote_doc_name: str
    display_name: str


class GeminiVectorStore:
    """Programmatic uploader for Google Gemini File Search Stores (managed vector store)."""

    def __init__(
        self,
        api_key: str,
        *,
        store_name: str = "",
        store_display_name: str = "beacon-kb-store",
        embedding_model: str = "models/gemini-embedding-001",
        chunk_max_tokens: int = 400,
        chunk_overlap_tokens: int = 40,
        poll_interval: float = 2.0,
    ) -> None:
        if not api_key:
            raise ValueError("API_KEY or GEMINI_API_KEY is required for GeminiVectorStore")
        self.client = genai.Client(api_key=api_key)
        self.store_name = store_name
        self.store_display_name = store_display_name
        self.embedding_model = embedding_model
        self.chunk_max_tokens = chunk_max_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.poll_interval = poll_interval

    def ensure_store(self) -> str:
        """Return an existing File Search Store name or create a new one via API."""
        if self.store_name:
            try:
                existing = self.client.file_search_stores.get(name=self.store_name)
                logger.info("Using existing File Search Store: %s", existing.name)
                return existing.name
            except Exception as exc:
                logger.warning("Configured store %s unavailable (%s); checking by display name", self.store_name, exc)

        for store in self.client.file_search_stores.list():
            if getattr(store, "display_name", "") == self.store_display_name:
                self.store_name = store.name
                logger.info("Reusing File Search Store '%s': %s", self.store_display_name, store.name)
                return store.name

        create_cfg: dict[str, str] = {"display_name": self.store_display_name}
        if self.embedding_model:
            create_cfg["embedding_model"] = self.embedding_model
        created = self.client.file_search_stores.create(config=create_cfg)
        self.store_name = created.name
        logger.info("Created File Search Store '%s': %s", self.store_display_name, created.name)
        return created.name

    def delete_document(self, remote_doc_name: str) -> None:
        if not remote_doc_name:
            return
        try:
            self.client.file_search_stores.documents.delete(
                name=remote_doc_name,
                config={"force": True},
            )
            logger.info("Deleted stale vector document: %s", remote_doc_name)
        except Exception as exc:
            logger.warning("Could not delete stale document %s: %s", remote_doc_name, exc)

    def upload_markdown(
        self,
        file_path: Path,
        *,
        display_name: str,
        article_url: str,
        article_id: int,
        replace_doc_name: str = "",
    ) -> UploadResult:
        """Upload a single Markdown file directly to the File Search Store via API."""
        store = self.ensure_store()
        if replace_doc_name:
            self.delete_document(replace_doc_name)

        last_err: Exception | None = None
        operation = None
        for attempt in range(1, 5):
            try:
                operation = self.client.file_search_stores.upload_to_file_search_store(
                    file=str(file_path),
                    file_search_store_name=store,
                    config={
                        "display_name": display_name,
                        "mime_type": "text/markdown",
                        "chunking_config": {
                            "white_space_config": {
                                "max_tokens_per_chunk": self.chunk_max_tokens,
                                "max_overlap_tokens": self.chunk_overlap_tokens,
                            }
                        },
                        "custom_metadata": [
                            {"key": "article_url", "string_value": article_url},
                            {"key": "article_id", "numeric_value": article_id},
                        ],
                    },
                )
                break
            except Exception as exc:
                last_err = exc
                wait_s = min(30, attempt * 5)
                logger.warning(
                    "Upload attempt %d/4 failed for %s (%s); retrying in %ds",
                    attempt,
                    display_name,
                    exc,
                    wait_s,
                )
                time.sleep(wait_s)
        if operation is None:
            raise RuntimeError(f"Upload failed for {display_name}: {last_err}") from last_err

        while not operation.done:
            time.sleep(self.poll_interval)
            operation = self.client.operations.get(operation)

        if getattr(operation, "error", None):
            raise RuntimeError(f"Upload failed for {display_name}: {operation.error}")

        doc_name = ""
        resp = getattr(operation, "response", None)
        if resp is not None:
            doc_name = getattr(resp, "document_name", "") or getattr(resp, "name", "") or ""
        return UploadResult(remote_doc_name=doc_name, display_name=display_name)

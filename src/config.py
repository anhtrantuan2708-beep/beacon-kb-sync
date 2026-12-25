from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

# Essential support articles guaranteed to be included alongside the newest articles
# so core support workflows (including the YouTube video guide) are always indexed.
SEED_ARTICLE_IDS: tuple[int, ...] = (
    360051014713,  # How to Use YouTube with OptiSigns
    18823504383891,  # Getting Started guide
    360060202914,  # How to use YouTube Channel with OptiSigns
    48626115821459,  # How to Use the YouTube Dashboard App
    360021855653,  # OptiSigns-enabled devices
)


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    locale: str
    max_articles: int
    store_name: str
    store_display_name: str
    embedding_model: str
    chat_model: str
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    articles_dir: Path
    state_file: Path
    report_file: Path
    dry_run: bool


def load_settings(root_dir: Path | None = None) -> Settings:
    load_dotenv()
    base = root_dir or Path(__file__).resolve().parent.parent
    api_key = (os.getenv("API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    return Settings(
        api_key=api_key,
        base_url=os.getenv("KB_BASE_URL", "https://support.optisigns.com").rstrip("/"),
        locale=os.getenv("KB_LOCALE", "en-us"),
        max_articles=int(os.getenv("MAX_ARTICLES", "45")),
        store_name=os.getenv("FILE_SEARCH_STORE_NAME", "").strip(),
        store_display_name=os.getenv("FILE_SEARCH_STORE_DISPLAY_NAME", "beacon-kb-store").strip(),
        embedding_model=os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001").strip(),
        chat_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        chunk_max_tokens=int(os.getenv("CHUNK_MAX_TOKENS", "400")),
        chunk_overlap_tokens=int(os.getenv("CHUNK_OVERLAP_TOKENS", "40")),
        articles_dir=Path(os.getenv("ARTICLES_DIR", str(base / "data" / "articles"))),
        state_file=Path(os.getenv("STATE_FILE", str(base / "state" / "manifest.json"))),
        report_file=Path(os.getenv("REPORT_FILE", str(base / "state" / "last_run_report.json"))),
        dry_run=os.getenv("DRY_RUN", "0").strip().lower() in {"1", "true", "yes"},
    )

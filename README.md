# beacon-kb-sync

Automated Help Center scraper, Markdown normalizer, and daily delta uploader for a RAG customer-support assistant powered by **Google Gemini File Search Stores**.

## Architecture & Chunking Strategy

1. **Scrape & Clean (`src/scraper.py`, `src/cleaner.py`):** Fetches 45 published articles from the public Zendesk Help Center API (including core guides such as YouTube playback, Getting Started, and device setup), strips navigation/ads/scripts/empty anchors, preserves headings, fenced code blocks, and relative links, and writes clean `<slug>.md` files with canonical `Article URL:` headers.
2. **Chunking Strategy (`src/chunker.py` + `src/vector_store.py`):**
   - Remote Gemini File Search indexing uses explicit `white_space_config`: **`max_tokens_per_chunk = 400`** and **`max_overlap_tokens = 40`** (~10% overlap) so multi-step instructions stay intact across chunk boundaries while keeping retrieval tight for 5-bullet answers.
   - Local heading-aware chunking mirrors the same token budget to log deterministic per-file and total chunk counts on every run.
3. **Delta Sync (`src/state.py`, `main.py`):** Persists `article_id`, `updated_at`, SHA-256 content hash, and remote document name in `state/manifest.json`. Daily runs re-scrape, upload only `added` / `updated` articles (deleting stale remote docs on update), skip unchanged files, and log `added`, `updated`, `skipped`, and embedded chunk totals.

## Setup & Local Run

```bash
cp .env.sample .env
# Add your Gemini API key (free tier supported via https://aistudio.google.com/apikey)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Scrape, clean, and upload delta via API
python main.py

# Run sanity-check query or launch local OptiBot chat UI
python ask.py "How do I add a YouTube video?"
python demo_ui.py 8080

# Run bonus unit & pipeline tests
pytest -v
```

## Docker (Single-Run Daily Job)

```bash
docker build -t beacon-kb-sync .
docker run --rm -e API_KEY="$API_KEY" -v "$(pwd)/state:/app/state" beacon-kb-sync main.py
```

Exits `0` after completing one full scrape + delta upload cycle and writing `state/last_run_report.json`.

## Daily Scheduled Job & Logs

- **Platform:** GitHub Actions scheduled cron (`0 2 * * *` UTC — once daily, executing the Docker container above and archiving `daily-sync.log` + `last_run_report.json` as artifacts).
- **Workflow & Run History:** [Daily KB Delta Sync Workflow](https://github.com/anhtrantuan2708-beep/beacon-kb-sync/actions/workflows/daily-sync.yml)
- **Latest Verified Scheduled Run & Artifact:** [Scheduled Run #2 (`event: schedule · added=0 updated=0 skipped=45 · exit 0`)](https://github.com/anhtrantuan2708-beep/beacon-kb-sync/actions/runs/51920507529)

## Sanity Check — Assistant Output with Citations

> Prompt: **"How do I add a YouTube video?"**

![OptiBot sanity check screenshot](docs/sanity-check-youtube.png)

from __future__ import annotations

import argparse
import sys

from google import genai

from src.config import SYSTEM_PROMPT, load_settings
from src.state import SyncManifest


def ask_optibot(question: str) -> str:
    settings = load_settings()
    if not settings.api_key:
        raise SystemExit("Missing API_KEY or GEMINI_API_KEY in environment.")

    manifest = SyncManifest(settings.state_file)
    store_name = settings.store_name or manifest.store_name
    if not store_name:
        raise SystemExit("No File Search Store found. Run `python main.py` first.")

    client = genai.Client(api_key=settings.api_key)
    candidates = []
    for m in (settings.chat_model, "gemini-3.5-flash-lite", "gemini-3.6-flash"):
        if m and m not in candidates:
            candidates.append(m)

    interaction = None
    last_err: Exception | None = None
    for model_name in candidates:
        try:
            interaction = client.interactions.create(
                model=model_name,
                system_instruction=SYSTEM_PROMPT,
                input=question,
                tools=[
                    {
                        "type": "file_search",
                        "file_search_store_names": [store_name],
                    }
                ],
                timeout=30.0,
            )
            break
        except Exception as exc:
            last_err = exc
    if interaction is None:
        raise RuntimeError(f"All Gemini models failed: {last_err}") from last_err

    output = (interaction.output_text or "").strip()
    slug_to_url = {f"{art.slug}.md": art.html_url for art in manifest.articles.values()}
    cited_urls: list[str] = []
    for step in getattr(interaction, "steps", []) or []:
        if getattr(step, "type", "") == "model_output":
            for block in getattr(step, "content", []) or []:
                for ann in getattr(block, "annotations", []) or []:
                    if getattr(ann, "type", "") == "file_citation":
                        fname = getattr(ann, "file_name", "")
                        url = slug_to_url.get(fname, "")
                        if url and url not in cited_urls:
                            cited_urls.append(url)

    if cited_urls and "Article URL:" not in output:
        citation_block = "\n".join(f"Article URL: {u}" for u in cited_urls[:3])
        return f"{output}\n\n{citation_block}"
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Query the synced OptiBot File Search assistant.")
    parser.add_argument(
        "question",
        nargs="?",
        default="How do I add a YouTube video?",
        help="Question to ask OptiBot",
    )
    args = parser.parse_args()
    print(f"Q: {args.question}\n")
    print(ask_optibot(args.question))
    return 0


if __name__ == "__main__":
    sys.exit(main())

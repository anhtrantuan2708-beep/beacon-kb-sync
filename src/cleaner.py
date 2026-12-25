from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from markdownify import MarkdownConverter

NOISE_TAGS = ("script", "style", "noscript", "nav", "footer", "aside", "iframe", "form")
NOISE_CLASS_RE = re.compile(
    r"(^|[\s_-])(ad|ads|advert|banner|promo|sidebar|breadcrumb|breadcrumbs|nav|navbar|footer|share|social|article-votes|article-relatives|recent-articles)([\s_-]|$)",
    re.IGNORECASE,
)


class _CleanMarkdownConverter(MarkdownConverter):
    def convert_pre(self, el, text, parent_tags=None):
        code = el.find("code")
        lang = ""
        raw = code.get_text() if code else el.get_text()
        if code and code.get("class"):
            for cls in code.get("class"):
                if cls.startswith("language-"):
                    lang = cls.removeprefix("language-")
                    break
        raw = raw.strip("\n")
        if not raw:
            return ""
        return f"\n\n```{lang}\n{raw}\n```\n\n"

    def convert_a(self, el, text, parent_tags=None):
        href = (el.get("href") or "").strip()
        label = (text or "").strip()
        if not label:
            return ""
        if not href or href.lower().startswith("javascript:"):
            return label
        return f"[{label}]({href})"

    def convert_img(self, el, text, parent_tags=None):
        alt = (el.get("alt") or "").strip()
        src = (el.get("src") or "").strip()
        if not src:
            return ""
        return f"![{alt}]({src})" if alt else ""


def slugify(title: str, article_id: int | None = None) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not slug:
        slug = f"article-{article_id or 'untitled'}"
    return slug[:90].rstrip("-")


def _strip_noise(soup: BeautifulSoup, base_host: str) -> None:
    for tag_name in NOISE_TAGS:
        for node in soup.find_all(tag_name):
            node.decompose()

    for node in list(soup.find_all(True)):
        if getattr(node, "attrs", None) is None:
            continue
        classes = " ".join(node.get("class") or [])
        node_id = node.get("id") or ""
        role = node.get("role") or ""
        if role in {"navigation", "banner", "complementary", "contentinfo"}:
            node.decompose()
            continue
        if classes and NOISE_CLASS_RE.search(classes):
            node.decompose()
            continue
        if node_id and NOISE_CLASS_RE.search(node_id):
            node.decompose()
            continue

    # Remove empty named anchors (<a name="..."></a>) commonly emitted by Zendesk
    for a in list(soup.find_all("a")):
        if not a.get_text(strip=True) and not a.find("img"):
            a.decompose()
            continue
        href = (a.get("href") or "").strip()
        if href.startswith("http://") or href.startswith("https://"):
            parsed = urlparse(href)
            if base_host and parsed.netloc.lower() == base_host.lower() and parsed.path.startswith("/hc/"):
                # Convert same-origin Help Center links into clean relative links
                rel = parsed.path
                if parsed.query:
                    rel += f"?{parsed.query}"
                if parsed.fragment:
                    rel += f"#{parsed.fragment}"
                a["href"] = rel


def html_to_markdown(html: str, base_url: str = "https://support.optisigns.com") -> str:
    if not html or not html.strip():
        return ""
    soup = BeautifulSoup(html, "html.parser")
    base_host = urlparse(base_url).netloc
    _strip_noise(soup, base_host)

    converter = _CleanMarkdownConverter(
        heading_style="ATX",
        bullets="-",
        strip=["span", "div"],
    )
    md = converter.convert_soup(soup)
    # Normalize whitespace and stray empty lines
    md = md.replace("\r\n", "\n").replace("\u00a0", " ")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def build_article_markdown(
    *,
    article_id: int,
    title: str,
    html_url: str,
    updated_at: str,
    body_html: str,
    base_url: str = "https://support.optisigns.com",
) -> tuple[str, str, str]:
    """Return (slug, full_markdown, content_sha256)."""
    clean_title = " ".join(title.split())
    slug = slugify(clean_title, article_id=article_id)
    body_md = html_to_markdown(body_html, base_url=base_url)

    doc = (
        f"---\n"
        f"id: {article_id}\n"
        f"title: \"{clean_title.replace('\"', '')}\"\n"
        f"slug: {slug}\n"
        f"article_url: {html_url}\n"
        f"updated_at: {updated_at}\n"
        f"---\n\n"
        f"# {clean_title}\n\n"
        f"Article URL: {html_url}\n\n"
        f"{body_md}\n"
    )
    digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()
    return slug, doc, digest

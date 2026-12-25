from src.cleaner import build_article_markdown, html_to_markdown, slugify


def test_strips_nav_ads_scripts_and_empty_anchors():
    raw_html = """
    <nav class="navbar"><a href="/">Home</a></nav>
    <div class="ad-banner">Buy now!</div>
    <script>alert('xss')</script>
    <p><a name="WhatYoullNeed"></a></p>
    <h2>What You'll Need</h2>
    <p>Visit the <a href="https://support.optisigns.com/hc/en-us/articles/18823504383891">Getting Started guide</a>
    or jump to <a href="#Setup">Setup</a>.</p>
    <pre><code class="language-bash">docker run -e API_KEY=test app main.py</code></pre>
    <footer>Copyright footer</footer>
    """
    md = html_to_markdown(raw_html)
    assert "Buy now!" not in md
    assert "alert('xss')" not in md
    assert "Copyright footer" not in md
    assert "## What You'll Need" in md
    assert "[Getting Started guide](/hc/en-us/articles/18823504383891)" in md
    assert "[Setup](#Setup)" in md
    assert "```bash\ndocker run -e API_KEY=test app main.py\n```" in md


def test_build_article_markdown_frontmatter_and_hash_stability():
    slug1, doc1, hash1 = build_article_markdown(
        article_id=360051014713,
        title="How to Use YouTube with OptiSigns",
        html_url="https://support.optisigns.com/hc/en-us/articles/360051014713",
        updated_at="2026-11-25T18:07:32Z",
        body_html="<h2>Steps</h2><p>Paste the YouTube URL.</p>",
    )
    slug2, doc2, hash2 = build_article_markdown(
        article_id=360051014713,
        title="How to Use YouTube with OptiSigns",
        html_url="https://support.optisigns.com/hc/en-us/articles/360051014713",
        updated_at="2026-11-25T18:07:32Z",
        body_html="<h2>Steps</h2><p>Paste the YouTube URL.</p>",
    )
    assert slug1 == "how-to-use-youtube-with-optisigns"
    assert slug1 == slug2
    assert doc1 == doc2
    assert hash1 == hash2
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713" in doc1


def test_slugify_handles_special_chars():
    assert slugify("How to Use: 25Live / Zoom App?!") == "how-to-use-25live-zoom-app"

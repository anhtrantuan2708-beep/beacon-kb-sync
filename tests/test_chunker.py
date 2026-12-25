from src.chunker import chunk_markdown


def test_heading_aware_chunking_splits_sections():
    md = (
        "---\nid: 1\n---\n\n"
        "# Main Guide\n\nIntro paragraph.\n\n"
        "## Section One\n\n" + ("alpha " * 60) + "\n\n"
        "## Section Two\n\n" + ("beta " * 60) + "\n"
    )
    chunks = chunk_markdown(md, max_tokens=200, overlap_tokens=20)
    assert len(chunks) >= 3
    headings = [c.heading for c in chunks]
    assert "Main Guide" in headings
    assert "Section One" in headings
    assert "Section Two" in headings


def test_long_section_splits_with_sliding_overlap():
    long_md = "# Long Guide\n\n" + " ".join(f"word{i}" for i in range(600))
    chunks = chunk_markdown(long_md, max_tokens=200, overlap_tokens=40)
    assert len(chunks) >= 4
    # Consecutive chunks should overlap
    tail_word = chunks[0].text.split()[-1]
    assert tail_word in chunks[1].text

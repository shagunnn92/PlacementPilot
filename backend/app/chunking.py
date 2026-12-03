"""Word-based chunking that keeps each chunk as an exact source substring."""

import re


def chunk_text(text: str, max_words: int = 120, overlap_words: int = 20) -> list[str]:
    """Split text into readable pieces with overlap to preserve boundary context."""
    if max_words < 1:
        raise ValueError("max_words must be positive")
    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("overlap_words must be between zero and max_words - 1")

    word_spans = list(re.finditer(r"\S+", text))
    step = max_words - overlap_words
    chunks = []
    for start in range(0, len(word_spans), step):
        end = min(start + max_words, len(word_spans))
        # Slice the original string so evidence quotes remain verbatim.
        chunks.append(text[word_spans[start].start() : word_spans[end - 1].end()])
    return chunks

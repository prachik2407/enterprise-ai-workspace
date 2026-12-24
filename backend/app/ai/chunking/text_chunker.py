from dataclasses import dataclass


@dataclass
class TextChunk:
    """Represents a chunk of extracted document text."""

    text: str
    chunk_index: int

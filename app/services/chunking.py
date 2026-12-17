from app.schemas.document import TextChunk


def split_markdown(
        source: str,
        text: str,
        chunk_size: int = 800,
        chunk_overlap: int = 120,
) -> list[TextChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap 必须大于等于 0，且小于 chunk_size")

    chunks: list[TextChunk] = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        chunk = TextChunk(
            source=source,
            chunk_index=len(chunks),
            content=text[start:end],
            start_offset=start,
            end_offset=end,
        )
        chunks.append(chunk)

        if end == len(text):
            break

        start = end - chunk_overlap

    return chunks

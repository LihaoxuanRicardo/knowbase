from app.services.chunking import split_markdown


def test_split_markdown_with_overlap():
    chunks = split_markdown(
        source="note.md",
        text="ABCDEFGHIJ",
        chunk_size=4,
        chunk_overlap=1,
    )

    assert len(chunks) == 3
    assert [chunk.content for chunk in chunks] == [
        "ABCD",
        "DEFG",
        "GHIJ",
    ]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]
    assert [
        (chunk.start_offset, chunk.end_offset)
        for chunk in chunks
    ] == [(0, 4), (3, 7), (6, 10)]
    assert all(chunk.source == "note.md" for chunk in chunks)
from fastapi.testclient import TestClient
from app.main import app
import pytest
from hashlib import sha256

def test_upload_document_success():
    with TestClient(app) as client:
        response = client.post(
            "/api/documents/upload",
            files={
                "file": (
                    "note.md",
                    "  # 标题\n正文  ".encode("utf-8"),
                    "text/markdown",
                )
            },
        )
        assert response.status_code == 200
        assert response.json() == {
            "source": "note.md",
            "text": "# 标题\n正文",
            "content_hash": sha256(
                "# 标题\n正文".encode("utf-8")
            ).hexdigest(),
            "chunks": [
                {
                    "source": "note.md",
                    "chunk_index": 0,
                    "content": "# 标题\n正文",
                    "start_offset": 0,
                    "end_offset": 7,
                }
            ],
        }


@pytest.mark.parametrize(
    "filename, content, expected_status",
    [
        ("note.txt", b"hello", 415),
        ("empty.md", b"  \n", 400),
        ("invalid.md", b"\xff", 400),
        ("large.md", b"a" * (1024 * 1024 + 1), 413),
    ],
)
def test_upload_markdown_rejects_invalid_file(
        filename, content, expected_status
):
    with TestClient(app) as client:
        response = client.post(
            "/api/documents/upload",
            files={
                "file": (filename, content, "text/markdown",),
            },
        )

    assert response.status_code == expected_status
    assert isinstance(response.json()["detail"], str)

def test_upload_same_content_with_different_filenames():
    with TestClient(app) as client:
        first = client.post(
            "/api/documents/upload",
            files={"file": ("first.md", b"hello", "text/markdown")},
        )
        second = client.post(
            "/api/documents/upload",
            files={"file": ("second.md", b"hello", "text/markdown")},
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["content_hash"] == second.json()["content_hash"]
from pathlib import Path


def load_markdown(file_path: str) -> dict:
    path = Path(file_path)
    text = path.read_text(encoding='utf-8')
    return parse_markdown(str(path), text)


def parse_markdown(source: str, text: str) -> dict:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Markdown 正文不能为空")
    return {
        "source": source,
        "text": cleaned,
    }

import io

from pypdf import PdfReader


def pdf_text(data: bytes) -> str | None:
    try:
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return None
    return text if len("".join(text.split())) >= 50 else None

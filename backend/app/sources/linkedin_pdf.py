import io

from pypdf import PdfReader


def _link_uris(page) -> list[str]:
    uris = []
    for ref in page.get("/Annots") or []:
        action = ref.get_object().get("/A") or {}
        if isinstance(uri := action.get("/URI"), str):
            uris.append(uri)
    return uris


def pdf_text(data: bytes) -> str | None:
    try:
        pages = PdfReader(io.BytesIO(data)).pages
        text = "\n".join(page.extract_text() or "" for page in pages)
        links = list(dict.fromkeys(u for page in pages for u in _link_uris(page)))
    except Exception:
        return None
    if len("".join(text.split())) < 50:
        return None
    return text + ("\n\nLinks:\n" + "\n".join(links) if links else "")

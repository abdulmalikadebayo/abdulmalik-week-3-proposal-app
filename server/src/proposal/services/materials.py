import io
from pathlib import PurePath

from pypdf import PdfReader

from .errors import MaterialError

MAX_BYTES = 4 * 1024 * 1024
MAX_CHARACTERS = 100_000
MAX_FILES = 5
MIN_PDF_WORDS = 50


def _pdf_text(content: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(content))
        # An empty password opens files that only restrict printing or copying.
        locked = reader.is_encrypted and not reader.decrypt("")
        pages = [] if locked else [page.extract_text() for page in reader.pages]
    except Exception as error:  # pypdf raises many types on malformed files
        raise MaterialError(
            "This PDF is damaged and cannot be read. Export it again and retry."
        ) from error
    if locked:
        raise MaterialError(
            "This PDF needs a password. Upload a copy without one, or paste the text."
        )
    text = "\n".join(pages)
    if len(text.split()) < MIN_PDF_WORDS:
        raise MaterialError(
            "This PDF has almost no readable text, so it is probably a scan. "
            "Paste the text instead."
        )
    if blank := [str(n) for n, page in enumerate(pages, start=1) if not page.strip()]:
        raise MaterialError(
            f"{'Pages' if len(blank) > 1 else 'Page'} {', '.join(blank)} of this PDF "
            "cannot be read, so Claude would miss them. Remove them, or paste the text "
            "instead."
        )
    return text


def extract_text(name: str, content: bytes) -> str:
    """Return the readable text of an upload, or explain why there is none."""
    if len(content) > MAX_BYTES:
        raise MaterialError("This file is larger than 4 MB.")
    suffix = PurePath(name).suffix.lower()
    if suffix not in (".pdf", ".txt", ".md"):
        raise MaterialError("Upload a PDF, TXT or MD file.")
    if not content.strip():
        raise MaterialError("This file is empty.")

    if suffix == ".pdf":
        text = _pdf_text(content)
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise MaterialError(
                "This file is not plain UTF-8 text. Save it as UTF-8, or paste the text."
            ) from error

    text = text.replace("\x00", "").strip()
    if len(text) > MAX_CHARACTERS:
        raise MaterialError(
            "This file has more than 100,000 characters. Upload only the relevant part."
        )
    return text

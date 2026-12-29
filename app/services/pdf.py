import re
from io import BytesIO

import pdfplumber
from fastapi import HTTPException
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from app.config.settings import settings


def extract_pages(data: bytes) -> list[str]:
    if not data:
        raise HTTPException(400, "Empty file.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(400, "Expected a PDF file.")
    if b"%%EOF" not in data[-2048:]:
        raise HTTPException(400, "Incomplete PDF.")

    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            if pdf.doc.encryption:
                raise HTTPException(400, "Password-protected PDF.")
            pages = [page.extract_text().replace("\x00", "").splitlines() for page in pdf.pages]
    except (PdfminerException, PSException, ValueError, TypeError, IndexError, KeyError) as exc:
        # pdfplumber can wrap the original password exception.
        if isinstance(exc, PDFPasswordIncorrect) or isinstance(
            exc.__context__, PDFPasswordIncorrect
        ):
            raise HTTPException(400, "Password-protected PDF.") from None
        raise HTTPException(400, "Corrupt or unreadable PDF.") from None

    # Keep empty pages in the list so page numbers in citations stay correct.
    for lines in pages:
        if lines:
            lines[-1] = re.sub(r"(?i)\s*\bpage\s+\d+(?:\s+of\s+\d+)?\s*$", "", lines[-1]).strip()
            if not lines[-1] or lines[-1].isdigit():
                lines.pop()

    for edge in (0, -1):
        margins = [lines[edge] for lines in pages if len(lines) > 1]
        if len(margins) >= 2 and len(set(margins)) == 1:
            for lines in pages:
                if len(lines) > 1:
                    lines.pop(edge)

    result = ["\n".join(lines).strip() for lines in pages]
    if not any(char.isalnum() for text in result for char in text):
        raise HTTPException(400, "PDF has no readable text.")
    return result


def make_chunks(pages: list[str]) -> list[dict]:
    chunks = []
    for page, text in enumerate(pages, 1):
        start = 0
        while start < len(text):
            end = min(start + settings.chunk_size, len(text))
            # Prefer a line break so a table row stays together.
            if end < len(text):
                cut = text.rfind("\n", start + settings.chunk_overlap + 1, end)
                if cut != -1:
                    end = cut
            content = text[start:end].strip()
            if content:
                chunks.append({"page": page, "chunk_index": len(chunks), "content": content})
            if end == len(text):
                break
            start = end - settings.chunk_overlap
            # Start the overlap on a complete line when possible.
            newline = text.find("\n", start, end)
            if newline != -1:
                start = newline + 1
    return chunks

import re
from pathlib import Path
from typing import List, Dict, Any, Tuple
from pypdf import PdfReader

HEADING_PATTERN = re.compile(
    r"^(?:#{1,4}\s+.+|(?:Chapter|Unit|Module|Section|Topic|Part)\s+[\dA-Za-z.]+.*|\d+(?:\.\d+)*[.)]\s+[A-Z][^\n]{2,80}|[A-Z][A-Z0-9\s,&:-]{4,60})$"
)


def _detect_section_heading(text: str, current_heading: str) -> str:
    for line in text.splitlines():
        clean = line.strip()
        if not clean or len(clean) > 90:
            continue
        if HEADING_PATTERN.match(clean):
            return clean.lstrip("# ").strip()
    return current_heading


def _split_pages_from_text(raw_text: str) -> List[Tuple[int, str]]:
    """Split plain text/markdown into logical pages with 1-based page numbers."""
    if "\f" in raw_text:
        parts = raw_text.split("\f")
        return [(idx + 1, p.strip()) for idx, p in enumerate(parts) if p.strip()]

    # Check for explicit '--- Page N ---' markers
    page_marker = re.compile(r"(?im)^[-=]{2,}\s*page\s+(\d+)\s*[-=]{2,}$")
    matches = list(page_marker.finditer(raw_text))
    if matches:
        pages: List[Tuple[int, str]] = []
        for i, m in enumerate(matches):
            pnum = int(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(raw_text)
            body = raw_text[start:end].strip()
            if body:
                pages.append((pnum, body))
        if pages:
            return pages

    # Otherwise chunk into ~1500-char pseudo-pages on paragraph boundaries
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw_text) if p.strip()]
    pages = []
    buf: List[str] = []
    char_count = 0
    page_num = 1
    for para in paragraphs:
        if buf and char_count + len(para) > 1500:
            pages.append((page_num, "\n\n".join(buf)))
            page_num += 1
            buf = [para]
            char_count = len(para)
        else:
            buf.append(para)
            char_count += len(para)
    if buf:
        pages.append((page_num, "\n\n".join(buf)))
    return pages or [(1, raw_text.strip())]


def extract_pages(file_path: Path) -> List[Tuple[int, str]]:
    """Extract (page_number, text) pairs from a PDF or text/markdown file."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        pages: List[Tuple[int, str]] = []
        for idx, page in enumerate(reader.pages):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append((idx + 1, txt))
        return pages
    else:
        raw_text = file_path.read_text(encoding="utf-8", errors="ignore")
        return _split_pages_from_text(raw_text)


def extract_chunks_with_metadata(
    file_path: str | Path,
    filename: str,
    doc_type: str,
    user_id: int,
    document_id: int,
    chunk_size: int = 600,
    overlap: int = 100,
) -> Tuple[int, List[Dict[str, Any]]]:
    """
    Parse a PDF or text file page-by-page and split into overlapping chunks
    tagged with exact citation metadata (filename, doc_type, page, section_heading).
    """
    path = Path(file_path)
    pages = extract_pages(path)
    chunks: List[Dict[str, Any]] = []
    current_heading = "General"
    step = max(chunk_size - overlap, 200)

    chunk_index = 0
    for page_num, text in pages:
        current_heading = _detect_section_heading(text, current_heading)
        if len(text) <= chunk_size:
            chunk_heading = _detect_section_heading(text, current_heading)
            chunks.append(
                {
                    "id": f"u{user_id}_d{document_id}_c{chunk_index}",
                    "text": text,
                    "metadata": {
                        "user_id": int(user_id),
                        "document_id": int(document_id),
                        "filename": filename,
                        "doc_type": doc_type,
                        "page": int(page_num),
                        "section_heading": chunk_heading,
                    },
                }
            )
            chunk_index += 1
            continue

        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            # Snap end forward/backward slightly to avoid splitting mid-word
            if end < len(text):
                space_idx = text.rfind(" ", start + step, end + 40 if end + 40 <= len(text) else end)
                if space_idx > start + 150:
                    end = space_idx
            piece = text[start:end].strip()
            if piece:
                chunk_heading = _detect_section_heading(piece, current_heading)
                current_heading = chunk_heading
                chunks.append(
                    {
                        "id": f"u{user_id}_d{document_id}_c{chunk_index}",
                        "text": piece,
                        "metadata": {
                            "user_id": int(user_id),
                            "document_id": int(document_id),
                            "filename": filename,
                            "doc_type": doc_type,
                            "page": int(page_num),
                            "section_heading": chunk_heading,
                        },
                    }
                )
                chunk_index += 1
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)

    return len(pages), chunks

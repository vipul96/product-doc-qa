import re
from pathlib import Path

import fitz

from app.config import settings

SECTION_KEYWORDS: dict[str, list[str]] = {
    "exclusions": [
        "exclusion",
        "not covered",
        "shall not pay",
        "we will not pay",
        "excluded",
    ],
    "waiting_period": [
        "waiting period",
        "pre-existing",
        "pre existing",
        "ped",
        "initial waiting",
    ],
    "coverage": [
        "coverage",
        "benefit",
        "covered",
        "sum insured",
        "room rent",
        "maternity",
        "day care",
    ],
    "claim_process": [
        "claim",
        "reimbursement",
        "cashless",
        "pre-authorization",
        "pre authorization",
        "tpa",
        "document required",
    ],
}


def detect_section(text: str, default: str = "general") -> str:
    lowered = text.lower()
    scores: dict[str, int] = {}

    for section, keywords in SECTION_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in lowered)
        if score:
            scores[section] = score

    if not scores:
        return default

    return max(scores, key=scores.get)


def extract_pages(pdf_path: Path) -> list[dict]:
    doc = fitz.open(pdf_path)
    pages: list[dict] = []
    for index, page in enumerate(doc):
        text = page.get_text("text").strip()
        if text:
            pages.append({"page": index + 1, "text": text})
    doc.close()
    return pages


def chunk_text(
    text: str,
    page: int,
    *,
    source_file: str,
    doc_type: str,
    language: str,
    default_section: str,
) -> list[dict]:
    size = settings.chunk_size
    overlap = settings.chunk_overlap
    chunks: list[dict] = []
    start = 0

    while start < len(text):
        end = start + size
        chunk_text_value = text[start:end].strip()
        if chunk_text_value:
            chunks.append(
                {
                    "text": chunk_text_value,
                    "page": page,
                    "source_file": source_file,
                    "doc_type": doc_type,
                    "section": detect_section(chunk_text_value, default=default_section),
                    "language": language,
                }
            )
        if end >= len(text):
            break
        start = end - overlap

    return chunks


def pdf_to_chunks(
    pdf_path: Path,
    *,
    doc_type: str = "other",
    language: str = "en",
    default_section: str = "general",
) -> list[dict]:
    source_file = pdf_path.name
    all_chunks: list[dict] = []

    for page in extract_pages(pdf_path):
        all_chunks.extend(
            chunk_text(
                page["text"],
                page["page"],
                source_file=source_file,
                doc_type=doc_type,
                language=language,
                default_section=default_section,
            )
        )

    return all_chunks


def normalize_product_id(product_id: str) -> str:
    cleaned = product_id.strip().lower()
    cleaned = re.sub(r"[^a-z0-9_-]+", "_", cleaned)
    return cleaned.strip("_") or "default"

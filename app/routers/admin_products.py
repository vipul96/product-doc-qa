from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.auth import verify_admin
from app.config import UPLOAD_DIR
from app.models import IngestUrlRequest, ProductSummary, UploadResponse
from app.services.pdf_downloader import download_pdf, filename_from_url
from app.services.pdf_loader import pdf_to_chunks
from app.services.vector_store import vector_store

router = APIRouter(
    prefix="/admin/products",
    tags=["admin"],
    dependencies=[Depends(verify_admin)],
)


def _index_pdf(
    product_id: str,
    pdf_path: Path,
    *,
    doc_type: str,
    language: str,
) -> UploadResponse:
    chunks = pdf_to_chunks(pdf_path, doc_type=doc_type, language=language)
    if not chunks:
        raise HTTPException(status_code=400, detail="Could not extract text from PDF.")

    pages = max(chunk["page"] for chunk in chunks)
    indexed = vector_store.index_product(product_id, chunks)

    return UploadResponse(
        product_id=product_id,
        filename=pdf_path.name,
        pages=pages,
        chunks_indexed=indexed,
        doc_type=doc_type,
        language=language,
        message=f"Product '{product_id}' is ready — customers can now ask questions about it.",
    )


@router.get("", response_model=list[ProductSummary])
def list_products() -> list[ProductSummary]:
    return [ProductSummary(**item) for item in vector_store.list_products()]


@router.post("/{product_id}/ingest-url", response_model=UploadResponse)
async def ingest_product_pdf_url(product_id: str, body: IngestUrlRequest) -> UploadResponse:
    product_dir = UPLOAD_DIR / product_id
    product_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = product_dir / filename_from_url(body.url)

    try:
        await download_pdf(body.url, pdf_path)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Failed to download PDF: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _index_pdf(
        product_id,
        pdf_path,
        doc_type=body.doc_type,
        language=body.language,
    )


@router.post("/{product_id}/upload", response_model=UploadResponse)
async def upload_product_pdf(
    product_id: str,
    file: UploadFile = File(...),
    doc_type: str = "other",
    language: str = "en",
) -> UploadResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    safe_name = Path(file.filename).name
    product_dir = UPLOAD_DIR / product_id
    product_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = product_dir / safe_name

    content = await file.read()
    pdf_path.write_bytes(content)

    return _index_pdf(product_id, pdf_path, doc_type=doc_type, language=language)

import asyncio

from fastapi import APIRouter, HTTPException

from app.models import QueryRequest, QueryResponse, SourceChunk
from app.services.rag import answer_question

router = APIRouter(prefix="/products", tags=["query"])


@router.post("/{product_id}/query", response_model=QueryResponse)
async def query_product(product_id: str, body: QueryRequest) -> QueryResponse:
    try:
        answer, sources = await asyncio.to_thread(
            answer_question,
            product_id,
            body.question,
            doc_type=body.doc_type,
            section=body.section,
            language=body.language,
            top_k=body.top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc

    return QueryResponse(
        product_id=product_id,
        question=body.question,
        answer=answer,
        sources=[SourceChunk(**source) for source in sources],
    )

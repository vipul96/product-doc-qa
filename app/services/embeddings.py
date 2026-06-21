from functools import lru_cache

from sentence_transformers import SentenceTransformer

from app.config import settings


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(settings.embedding_model)


def preload_embedding_model() -> None:
    """Load embedding model at startup so the first query is fast."""
    get_embedding_model()


@lru_cache(maxsize=512)
def _embed_query_cached(text: str) -> tuple[float, ...]:
    model = get_embedding_model()
    vector = model.encode(text, show_progress_bar=False, normalize_embeddings=True)
    return tuple(vector.tolist())


def embed_query(text: str) -> list[float]:
    return list(_embed_query_cached(text.strip()))


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    if len(texts) == 1:
        return [embed_query(texts[0])]

    model = get_embedding_model()
    vectors = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
    return vectors.tolist()

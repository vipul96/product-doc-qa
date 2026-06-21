import uuid
from typing import Any

import chromadb

from app.config import CHROMA_DIR, settings
from app.services.embeddings import embed_query, embed_texts
from app.services.pdf_loader import normalize_product_id


class VectorStore:
    def __init__(self) -> None:
        self.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self._collections: dict[str, Any] = {}

    def _collection_name(self, product_id: str) -> str:
        return f"product_{normalize_product_id(product_id)}"

    def _get_collection(self, product_id: str):
        name = self._collection_name(product_id)
        if name not in self._collections:
            self._collections[name] = self.client.get_collection(name=name)
        return self._collections[name]

    def _build_where_filter(self, filters: dict[str, str | None]) -> dict[str, Any] | None:
        clauses: list[dict[str, Any]] = []
        for key, value in filters.items():
            if value:
                clauses.append({key: value})

        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def index_product(self, product_id: str, chunks: list[dict]) -> int:
        name = self._collection_name(product_id)
        collection = self._get_or_create_collection(name)
        self._collections[name] = collection

        if not chunks:
            return 0

        texts = [chunk["text"] for chunk in chunks]
        embeddings = embed_texts(texts)
        ids = [str(uuid.uuid4()) for _ in chunks]
        metadatas = [
            {
                "product_id": product_id,
                "page": chunk["page"],
                "source_file": chunk["source_file"],
                "doc_type": chunk["doc_type"],
                "section": chunk["section"],
                "language": chunk["language"],
            }
            for chunk in chunks
        ]

        collection.add(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)
        return len(chunks)

    def _get_or_create_collection(self, name: str):
        try:
            return self.client.get_collection(name=name)
        except Exception:
            return self.client.create_collection(name=name)

    def search(
        self,
        product_id: str,
        query: str,
        *,
        top_k: int | None = None,
        doc_type: str | None = None,
        section: str | None = None,
        language: str | None = None,
    ) -> list[dict]:
        collection = self._get_collection(product_id)
        query_embedding = embed_query(query)
        k = top_k or settings.top_k
        where = self._build_where_filter(
            {
                "doc_type": doc_type,
                "section": section,
                "language": language,
            }
        )

        query_kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": k,
        }
        if where:
            query_kwargs["where"] = where

        result = collection.query(**query_kwargs)
        return self._format_matches(result)

    def _format_matches(self, result: dict[str, Any]) -> list[dict]:
        matches: list[dict] = []
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        for text, metadata, distance in zip(documents, metadatas, distances, strict=True):
            matches.append(
                {
                    "text": text,
                    "page": metadata.get("page"),
                    "source_file": metadata.get("source_file"),
                    "doc_type": metadata.get("doc_type"),
                    "section": metadata.get("section"),
                    "language": metadata.get("language"),
                    "score": round(1 - distance, 4) if distance is not None else None,
                }
            )
        return matches

    def product_exists(self, product_id: str) -> bool:
        name = self._collection_name(product_id)
        try:
            self.client.get_collection(name=name)
            return True
        except Exception:
            return False

    def list_products(self) -> list[dict]:
        products: list[dict] = []
        for collection in self.client.list_collections():
            if not collection.name.startswith("product_"):
                continue

            product_id = collection.name.removeprefix("product_")
            data = collection.get(include=["metadatas"])
            metadatas = data.get("metadatas") or []
            source_files = sorted(
                {
                    metadata["source_file"]
                    for metadata in metadatas
                    if metadata and metadata.get("source_file")
                }
            )
            products.append(
                {
                    "product_id": product_id,
                    "chunk_count": len(metadatas),
                    "source_files": source_files,
                }
            )
        return products


vector_store = VectorStore()

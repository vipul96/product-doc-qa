from typing import Literal

from pydantic import BaseModel, Field

DocType = Literal["policy_wording", "brochure", "claim_guide", "faq", "other"]
Section = Literal[
    "coverage",
    "exclusions",
    "waiting_period",
    "claim_process",
    "general",
]
Language = Literal["en", "hi"]


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, examples=["What is the sum insured?"])
    doc_type: DocType | None = None
    section: Section | None = None
    language: Language | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, examples=["cataract waiting period"])
    doc_type: DocType | None = None
    section: Section | None = None
    language: Language | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class SourceChunk(BaseModel):
    text: str
    page: int | None = None
    score: float | None = None
    source_file: str | None = None
    doc_type: str | None = None
    section: str | None = None
    language: str | None = None


class QueryResponse(BaseModel):
    product_id: str
    question: str
    answer: str
    sources: list[SourceChunk]


class SearchResponse(BaseModel):
    product_id: str
    query: str
    results: list[SourceChunk]


class UploadResponse(BaseModel):
    product_id: str
    filename: str
    pages: int
    chunks_indexed: int
    doc_type: str
    language: str
    message: str


class IngestUrlRequest(BaseModel):
    url: str = Field(
        ...,
        min_length=1,
        examples=["https://d28c6jni2fmamz.cloudfront.net/Brochure_Super_Star_Web_026575d7c4.pdf"],
    )
    doc_type: DocType = "brochure"
    language: Language = "en"


class ProductSummary(BaseModel):
    product_id: str
    chunk_count: int
    source_files: list[str]


class ProductPublic(BaseModel):
    product_id: str
    label: str

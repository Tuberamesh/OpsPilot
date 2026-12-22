import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import DocumentStatus


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    media_type: str
    file_extension: str
    size_bytes: int
    checksum: str
    status: DocumentStatus
    embedding_model: str | None
    chunk_count: int
    processing_error: str | None
    created_at: datetime
    updated_at: datetime


class PaginatedDocuments(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    pages: int


class DocumentChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    page_number: int | None
    section: str | None
    source_start: int | None
    source_end: int | None
    source_metadata: dict[str, object]
    created_at: datetime


class PaginatedDocumentChunks(BaseModel):
    items: list[DocumentChunkResponse]
    total: int
    page: int
    page_size: int
    pages: int


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=20)
    document_id: uuid.UUID | None = None

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("Search query must contain at least three non-whitespace characters.")
        return normalized


class KnowledgeSearchResult(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    text: str
    page_number: int | None
    section: str | None
    score: float


class KnowledgeSearchResponse(BaseModel):
    query: str
    results: list[KnowledgeSearchResult]


class KnowledgeHealthResponse(BaseModel):
    status: str
    vector_count: int
    embedding_model: str
    embedding_dimension: int


class DocumentDeleteResponse(BaseModel):
    deleted: bool
    storage_cleanup_warning: str | None = None

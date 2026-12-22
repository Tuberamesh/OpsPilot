import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.embeddings import EmbeddingService
from app.rag.runtime import get_embedding_service, get_vector_store
from app.rag.vector_store import VectorStore
from app.schemas.knowledge import KnowledgeSearchResult


def retrieve_knowledge(
    query: str,
    session: Session,
    *,
    top_k: int | None = None,
    document_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    embeddings: EmbeddingService | None = None,
    vectors: VectorStore | None = None,
) -> list[KnowledgeSearchResult]:
    if document_id is not None:
        document = session.get(Document, document_id)
        if document is None:
            raise LookupError("Knowledge document not found.")
        if document.status != DocumentStatus.INDEXED:
            raise ValueError("Knowledge document is not indexed.")
        if owner_id is not None and document.uploaded_by != owner_id:
            raise LookupError("Knowledge document not found.")

    settings = get_settings()
    query_vector = (embeddings or get_embedding_service()).embed([query])[0]
    vector_store = vectors or get_vector_store()
    limit = top_k or settings.rag_top_k
    requested_document_id = str(document_id) if document_id else None
    if owner_id is not None:
        matches = vector_store.query(
            query_vector,
            top_k=limit,
            document_id=requested_document_id,
            owner_id=str(owner_id),
        )
    else:
        matches = vector_store.query(
            query_vector,
            top_k=limit,
            document_id=requested_document_id,
        )
    matched_ids = [uuid.UUID(match["id"]) for match in matches]
    if not matched_ids:
        return []

    chunks = session.scalars(
        select(DocumentChunk)
        .options(joinedload(DocumentChunk.document))
        .where(
            DocumentChunk.id.in_(matched_ids),
            DocumentChunk.document.has(Document.status == DocumentStatus.INDEXED),
            *(
                [DocumentChunk.document.has(Document.uploaded_by == owner_id)]
                if owner_id is not None
                else []
            ),
        )
    ).all()
    chunks_by_id = {chunk.id: chunk for chunk in chunks}
    return [
        KnowledgeSearchResult(
            chunk_id=chunk_id,
            document_id=chunks_by_id[chunk_id].document_id,
            document_name=chunks_by_id[chunk_id].document.original_filename,
            text=chunks_by_id[chunk_id].text,
            page_number=chunks_by_id[chunk_id].page_number,
            section=chunks_by_id[chunk_id].section,
            score=match["score"],
        )
        for match in matches
        if (chunk_id := uuid.UUID(match["id"])) in chunks_by_id
    ]

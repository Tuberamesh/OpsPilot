import uuid

import structlog
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.chunking import TextChunk, chunk_sections
from app.rag.embeddings import EmbeddingError, EmbeddingService
from app.rag.parsers import DocumentParseError, extract_document
from app.rag.vector_store import VectorStore, VectorStoreError

logger = structlog.get_logger(__name__)


class DocumentProcessingError(RuntimeError):
    pass


def process_document(
    session: Session,
    document: Document,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
    vectors: VectorStore,
) -> Document:
    vector_write_attempted = False
    try:
        sections = extract_document(content, document.file_extension)
        chunks = chunk_sections(
            sections,
            chunk_size=settings.rag_chunk_size,
            overlap=settings.rag_chunk_overlap,
        )
        if not chunks:
            raise DocumentParseError("No non-empty text chunks were produced.")

        vector_rows = [
            (
                str(uuid.uuid4()),
                chunk,
                _vector_metadata(document, chunk),
            )
            for chunk in chunks
        ]
        batch_size = settings.embedding_batch_size
        for offset in range(0, len(vector_rows), batch_size):
            batch = vector_rows[offset : offset + batch_size]
            vector_write_attempted = True
            vectors.upsert(
                [row[0] for row in batch],
                [row[1].text for row in batch],
                embeddings.embed([row[1].text for row in batch]),
                [row[2] for row in batch],
            )

        for chunk_id, chunk, _metadata in vector_rows:
            session.add(
                DocumentChunk(
                    id=uuid.UUID(chunk_id),
                    document_id=document.id,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    source_start=chunk.source_start,
                    source_end=chunk.source_end,
                    source_metadata={
                        "page_number": chunk.page_number,
                        "section": chunk.section,
                    },
                )
            )
        document.status = DocumentStatus.INDEXED
        document.embedding_model = settings.embedding_model
        document.chunk_count = len(chunks)
        document.processing_error = None
        session.commit()
        session.refresh(document)
        return document
    except Exception as error:
        session.rollback()
        cleanup_failed = False
        if vector_write_attempted:
            try:
                vectors.delete_document(str(document.id))
            except Exception:
                cleanup_failed = True
                logger.exception(
                    "failed to roll back document vectors",
                    document_id=str(document.id),
                )

        failed_document = session.get(Document, document.id)
        if failed_document is None:
            raise DocumentProcessingError("Document processing record disappeared.") from error
        session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == failed_document.id)
        )
        failed_document.status = DocumentStatus.FAILED
        failed_document.chunk_count = 0
        failed_document.embedding_model = None
        failed_document.processing_error = _public_processing_error(error)
        if cleanup_failed:
            failed_document.processing_error += " Vector cleanup also failed; manual reconciliation is required."
        try:
            session.commit()
        except Exception as persistence_error:
            session.rollback()
            logger.exception(
                "failed to persist document processing failure",
                document_id=str(document.id),
            )
            raise DocumentProcessingError(
                "Processing failed and its failure status could not be saved."
            ) from persistence_error

        logger.error(
            "document processing failed",
            document_id=str(document.id),
            error_type=type(error).__name__,
            vector_cleanup_failed=cleanup_failed,
        )
        return failed_document


def _vector_metadata(document: Document, chunk: TextChunk) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "document_id": str(document.id),
        "original_filename": document.original_filename,
        "file_extension": document.file_extension,
        "chunk_index": chunk.chunk_index,
        "source_start": chunk.source_start,
        "source_end": chunk.source_end,
    }
    if document.uploaded_by is not None:
        metadata["uploaded_by"] = str(document.uploaded_by)
    if chunk.page_number is not None:
        metadata["page_number"] = chunk.page_number
    if chunk.section is not None:
        metadata["section"] = chunk.section
    return metadata


def _public_processing_error(error: Exception) -> str:
    if isinstance(error, DocumentParseError):
        return str(error)
    if isinstance(error, EmbeddingError):
        return "Embedding generation failed. Check model configuration and local model availability."
    if isinstance(error, VectorStoreError):
        return "Vector indexing failed. Check the local vector store."
    return "An unexpected document processing error occurred. Check the application logs."

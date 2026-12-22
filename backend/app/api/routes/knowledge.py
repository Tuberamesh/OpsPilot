import hashlib
import math
import re
import uuid
from pathlib import Path, PurePosixPath

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import AdminUser, AuthenticatedUser, EngineerOrAdmin
from app.core.config import Settings, get_settings
from app.database.connection import get_session
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.user import User, UserRole
from app.rag.embeddings import EmbeddingService
from app.rag.processing import process_document
from app.rag.retrieval import retrieve_knowledge
from app.rag.runtime import get_embedding_service, get_vector_store
from app.rag.vector_store import VectorStore, VectorStoreError
from app.schemas.knowledge import (
    DocumentDeleteResponse,
    DocumentResponse,
    KnowledgeHealthResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    PaginatedDocumentChunks,
    PaginatedDocuments,
)
from app.services.audit import add_audit_event
from app.services.authorization import get_visible_document

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])

ALLOWED_MEDIA_TYPES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/x-markdown", "text/plain"},
}


@router.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> Document:
    settings = get_settings()
    filename = _safe_original_filename(file.filename or "")
    extension = PurePosixPath(filename).suffix.lower()
    if extension not in ALLOWED_MEDIA_TYPES:
        raise HTTPException(status_code=415, detail="Only PDF, TXT, and Markdown documents are supported.")
    media_type = (file.content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if media_type not in ALLOWED_MEDIA_TYPES[extension]:
        raise HTTPException(status_code=415, detail="File extension and MIME type do not match.")

    content = file.file.read(settings.max_upload_size_bytes + 1)
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="Document exceeds the configured upload size limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded document is empty.")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded content is not a valid PDF file.")

    checksum = hashlib.sha256(content).hexdigest()
    existing = session.scalar(select(Document).where(Document.checksum == checksum))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A document with identical content already exists.",
        )

    embedding_service = get_embedding_service()
    vectors = get_vector_store()
    upload_directory = settings.resolve_path(settings.upload_directory)
    upload_directory.mkdir(parents=True, exist_ok=True)
    document_id = uuid.uuid4()
    storage_path = upload_directory / f"{document_id.hex}{extension}"
    with storage_path.open("xb") as stored_file:
        stored_file.write(content)

    document = Document(
        id=document_id,
        uploaded_by=user.id,
        original_filename=filename,
        media_type=media_type,
        file_extension=extension,
        checksum=checksum,
        size_bytes=len(content),
        status=DocumentStatus.PROCESSING,
        storage_path=str(storage_path),
        embedding_model=settings.embedding_model,
    )
    session.add(document)
    try:
        session.commit()
        session.refresh(document)
    except Exception:
        session.rollback()
        storage_path.unlink(missing_ok=True)
        raise

    processed = process_document(
        session=session,
        document=document,
        content=content,
        settings=settings,
        embeddings=embedding_service,
        vectors=vectors,
    )
    add_audit_event(
        session,
        actor_id=user.id,
        action="knowledge.document_uploaded",
        resource_type="knowledge_document",
        resource_id=str(document_id),
        outcome="success" if processed.status == DocumentStatus.INDEXED else "failure",
        details={"status": processed.status.value, "size_bytes": processed.size_bytes},
    )
    session.commit()
    return processed


@router.get("/documents", response_model=PaginatedDocuments)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> PaginatedDocuments:
    filters = [] if user.role == UserRole.ADMIN else [Document.uploaded_by == user.id]
    if status_filter:
        filters.append(Document.status == status_filter)
    total = session.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    documents = session.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.created_at.desc(), Document.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedDocuments(
        items=[DocumentResponse.model_validate(document) for document in documents],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> Document:
    return get_visible_document(session, document_id, user, request)


@router.get("/documents/{document_id}/chunks", response_model=PaginatedDocumentChunks)
def list_document_chunks(
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
) -> PaginatedDocumentChunks:
    get_visible_document(session, document_id, user, request)
    filters = [DocumentChunk.document_id == document_id]
    total = session.scalar(select(func.count()).select_from(DocumentChunk).where(*filters)) or 0
    chunks = session.scalars(
        select(DocumentChunk)
        .where(*filters)
        .order_by(DocumentChunk.chunk_index)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedDocumentChunks(
        items=chunks,
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.delete("/documents/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> DocumentDeleteResponse:
    document = get_visible_document(session, document_id, user, request)

    vectors = get_vector_store()
    embeddings = get_embedding_service()
    chunks = session.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    ).all()
    was_indexed = document.status == DocumentStatus.INDEXED
    storage_path = Path(document.storage_path)
    try:
        vectors.delete_document(str(document_id))
    except VectorStoreError as error:
        raise HTTPException(
            status_code=503,
            detail="Document vectors could not be removed; metadata was left unchanged.",
        ) from error
    add_audit_event(
        session,
        actor_id=user.id,
        action="knowledge.document_deleted",
        resource_type="knowledge_document",
        resource_id=str(document_id),
    )
    session.delete(document)
    try:
        session.commit()
    except Exception as error:
        session.rollback()
        if was_indexed:
            try:
                _restore_vectors(document, chunks, get_settings(), embeddings, vectors)
            except Exception:
                logger.exception(
                    "failed to restore vectors after document deletion rollback",
                    document_id=str(document_id),
                )
                failed_document = session.get(Document, document_id)
                if failed_document is not None:
                    failed_document.status = DocumentStatus.FAILED
                    failed_document.processing_error = (
                        "Vector index restoration failed after deletion was rolled back."
                    )
                    session.commit()
                raise HTTPException(
                    status_code=500,
                    detail="Document deletion failed and vector consistency requires manual recovery.",
                ) from error
        raise

    cleanup_warning = None
    try:
        storage_path.unlink(missing_ok=True)
    except OSError:
        cleanup_warning = "Document metadata and vectors were removed, but the stored file could not be deleted."
        logger.exception("failed to remove stored document file", document_id=str(document_id))
    return DocumentDeleteResponse(
        deleted=True,
        storage_cleanup_warning=cleanup_warning,
    )


@router.post("/search", response_model=KnowledgeSearchResponse)
def search_knowledge(
    payload: KnowledgeSearchRequest,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> KnowledgeSearchResponse:
    settings = get_settings()
    try:
        results = retrieve_knowledge(
            payload.query,
            session,
            top_k=payload.top_k or settings.rag_top_k,
            document_id=payload.document_id,
            owner_id=None if user.role == UserRole.ADMIN else user.id,
            embeddings=get_embedding_service(),
            vectors=get_vector_store(),
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    add_audit_event(
        session,
        actor_id=user.id,
        action="knowledge.search",
        resource_type="knowledge_base",
        resource_id="search",
        details={"result_count": len(results), "query_length": len(payload.query)},
    )
    session.commit()
    return KnowledgeSearchResponse(query=payload.query, results=results)


@router.get("/health", response_model=KnowledgeHealthResponse)
def knowledge_health(
    _admin: User = Depends(AdminUser),
    session: Session = Depends(get_session),
) -> KnowledgeHealthResponse:
    settings = get_settings()
    try:
        session.scalar(select(func.count()).select_from(Document))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Knowledge metadata database is unavailable.") from error
    try:
        vector_health = get_vector_store().health()
    except Exception as error:
        raise HTTPException(status_code=503, detail="Knowledge vector store is unavailable.") from error
    return KnowledgeHealthResponse(
        status="healthy",
        vector_count=int(vector_health["vector_count"]),
        embedding_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
    )


def _safe_original_filename(filename: str) -> str:
    portable = filename.replace("\\", "/")
    basename = PurePosixPath(portable).name
    sanitized = re.sub(r"[\x00-\x1f\x7f]", "", basename).strip()
    if not sanitized or sanitized in {".", ".."}:
        raise HTTPException(status_code=400, detail="A valid document filename is required.")
    extension = PurePosixPath(sanitized).suffix
    stem = sanitized[: -len(extension)] if extension else sanitized
    safe_extension = extension[:10]
    return f"{stem[: 255 - len(safe_extension)]}{safe_extension}"


def _restore_vectors(
    document: Document,
    chunks: list[DocumentChunk],
    settings: Settings,
    embeddings: EmbeddingService,
    vectors: VectorStore,
) -> None:
    for offset in range(0, len(chunks), settings.embedding_batch_size):
        batch = chunks[offset : offset + settings.embedding_batch_size]
        metadata: list[dict[str, str | int]] = []
        for chunk in batch:
            entry: dict[str, str | int] = {
                "document_id": str(document.id),
                "original_filename": document.original_filename,
                "file_extension": document.file_extension,
                "chunk_index": chunk.chunk_index,
                "source_start": chunk.source_start or 0,
                "source_end": chunk.source_end or 0,
            }
            if document.uploaded_by is not None:
                entry["uploaded_by"] = str(document.uploaded_by)
            if chunk.page_number is not None:
                entry["page_number"] = chunk.page_number
            if chunk.section is not None:
                entry["section"] = chunk.section
            metadata.append(entry)
        vectors.upsert(
            [str(chunk.id) for chunk in batch],
            [chunk.text for chunk in batch],
            embeddings.embed([chunk.text for chunk in batch]),
            metadata,
        )

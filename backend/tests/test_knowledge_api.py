import hashlib
import re
import uuid
from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import select

from app.api.routes import knowledge
from app.core.config import Settings
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.vector_store import ChromaVectorStore, VectorStoreError


class HashEmbeddingService:
    def __init__(self) -> None:
        self.model_name = "test-hash-embedding"
        self.dimension = 16

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimension
            for token in set(re.findall(r"[a-z0-9]+", text.lower())):
                index = int(hashlib.sha256(token.encode()).hexdigest()[:8], 16) % self.dimension
                vector[index] += 1.0
            norm = sum(value * value for value in vector) ** 0.5 or 1.0
            vectors.append([value / norm for value in vector])
        return vectors


def _configure_rag(
    monkeypatch,
    tmp_path,
    *,
    max_upload_size_bytes: int = 1024 * 1024,
    vector_store=None,
):
    settings = knowledge.get_settings().model_copy(
        update={
            "upload_directory": tmp_path / "uploads",
            "chroma_persist_directory": tmp_path / "chroma",
            "chroma_collection_name": f"test-{uuid.uuid4().hex}",
            "embedding_model": "test-hash-embedding",
            "embedding_dimension": 16,
            "embedding_batch_size": 2,
            "max_upload_size_bytes": max_upload_size_bytes,
            "rag_chunk_size": 100,
            "rag_chunk_overlap": 10,
            "rag_top_k": 5,
        }
    )
    store = vector_store or ChromaVectorStore(
        persist_directory=settings.resolve_path(settings.chroma_persist_directory),
        collection_name=settings.chroma_collection_name,
        embedding_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
    )
    monkeypatch.setattr(knowledge, "get_settings", lambda: settings)
    monkeypatch.setattr(knowledge, "get_embedding_service", HashEmbeddingService)
    monkeypatch.setattr(knowledge, "get_vector_store", lambda: store)
    return store


def _pdf_bytes_with_text(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_document_upload_list_chunks_search_delete(
    admin_client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    _configure_rag(monkeypatch, tmp_path)
    content = (
        b"# Payment API Troubleshooting\n\n"
        b"When the gateway returns 503, retry with exponential backoff and the same idempotency key."
    )
    upload = admin_client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("../payment-guide.md", content, "text/markdown")},
    )
    assert upload.status_code == 201
    document = upload.json()
    assert document["original_filename"] == "payment-guide.md"
    assert document["status"] == "indexed"
    assert document["chunk_count"] >= 1
    assert len(document["checksum"]) == 64

    listing = admin_client.get("/api/v1/knowledge/documents?page=1&page_size=1")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    document_id = document["id"]

    chunks = admin_client.get(f"/api/v1/knowledge/documents/{document_id}/chunks")
    assert chunks.status_code == 200
    assert any("idempotency key" in chunk["text"] for chunk in chunks.json()["items"])
    assert chunks.json()["items"][0]["section"] == "Payment API Troubleshooting"

    search = admin_client.post(
        "/api/v1/knowledge/search",
        json={"query": "payment gateway 503 retry idempotency"},
    )
    assert search.status_code == 200
    result = search.json()["results"][0]
    assert result["document_id"] == document_id
    assert result["document_name"] == "payment-guide.md"
    assert result["text"] in [chunk["text"] for chunk in chunks.json()["items"]]
    assert isinstance(result["score"], float)

    health = admin_client.get("/api/v1/knowledge/health")
    assert health.status_code == 200
    assert health.json()["vector_count"] == document["chunk_count"]

    deleted = admin_client.delete(f"/api/v1/knowledge/documents/{document_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert admin_client.get(f"/api/v1/knowledge/documents/{document_id}").status_code == 404
    assert admin_client.get("/api/v1/knowledge/documents").json()["total"] == 0
    assert admin_client.get("/api/v1/knowledge/health").json()["vector_count"] == 0
    assert list((tmp_path / "uploads").iterdir()) == []


def test_uploads_pdf_and_retains_page_metadata(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    _configure_rag(monkeypatch, tmp_path)
    response = client.post(
        "/api/v1/knowledge/documents",
        files={
            "file": (
                "payment.pdf",
                _pdf_bytes_with_text("Payment gateway retries use idempotency keys."),
                "application/pdf",
            )
        },
    )
    assert response.status_code == 201
    assert response.json()["status"] == "indexed"
    chunks = client.get(f"/api/v1/knowledge/documents/{response.json()['id']}/chunks")
    assert chunks.status_code == 200
    assert chunks.json()["items"][0]["page_number"] == 1
    assert "idempotency keys" in chunks.json()["items"][0]["text"]


def test_rejects_mime_mismatch_oversize_and_duplicate(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    _configure_rag(monkeypatch, tmp_path, max_upload_size_bytes=64)

    wrong_mime = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("notes.txt", b"Valid small text.", "application/pdf")},
    )
    assert wrong_mime.status_code == 415
    unsupported = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("notes.docx", b"unsupported", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert unsupported.status_code == 415

    too_large = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("notes.txt", b"x" * 65, "text/plain")},
    )
    assert too_large.status_code == 413

    content = b"Payment timeout triage notes with useful detail."
    first = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("notes.txt", content, "text/plain")},
    )
    assert first.status_code == 201
    duplicate = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("renamed.txt", content, "text/plain")},
    )
    assert duplicate.status_code == 409


def test_records_extraction_failures_without_indexing(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    _configure_rag(monkeypatch, tmp_path)
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("binary.txt", b"\xff\xfe", "text/plain")},
    )
    assert response.status_code == 201
    document = response.json()
    assert document["status"] == "failed"
    assert "UTF-8" in document["processing_error"]
    assert document["chunk_count"] == 0


def test_records_vector_failure_and_removes_partial_vectors(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    class BrokenVectorStore:
        def __init__(self):
            self.delete_calls = 0

        def upsert(self, ids, texts, embeddings, metadatas):
            raise VectorStoreError("simulated vector write failure")

        def delete_document(self, document_id):
            self.delete_calls += 1

        def health(self):
            return {"status": "healthy", "vector_count": 0}

        def delete_orphaned_documents(self, valid_document_ids):
            return 0

        def query(self, embedding, *, top_k, document_id=None):
            return []

    broken = BrokenVectorStore()
    _configure_rag(monkeypatch, tmp_path, vector_store=broken)
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("service.txt", b"Service connection troubleshooting notes.", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert "Vector indexing failed" in response.json()["processing_error"]
    assert broken.delete_calls == 1
    assert client.get("/api/v1/knowledge/documents").json()["total"] == 1


def test_search_validates_query_and_document_filter(
    client: TestClient,
    monkeypatch,
    tmp_path,
) -> None:
    _configure_rag(monkeypatch, tmp_path)
    invalid = client.post("/api/v1/knowledge/search", json={"query": "  "})
    assert invalid.status_code == 422

    missing_document = client.post(
        "/api/v1/knowledge/search",
        json={"query": "payment timeout", "document_id": str(uuid.uuid4())},
    )
    assert missing_document.status_code == 404


def test_document_deletion_requires_vector_consistency(
    client: TestClient,
    monkeypatch,
    tmp_path,
    db_session,
) -> None:
    from app.models.user import User

    class BrokenDeleteVectorStore:
        def delete_document(self, document_id):
            raise VectorStoreError("vector deletion unavailable")

    settings = knowledge.get_settings().model_copy(
        update={"upload_directory": tmp_path / "uploads"}
    )
    monkeypatch.setattr(knowledge, "get_settings", lambda: settings)
    monkeypatch.setattr(knowledge, "get_vector_store", BrokenDeleteVectorStore)

    engineer = db_session.scalar(select(User).where(User.email == "engineer@example.test"))
    assert engineer is not None
    document = Document(
        uploaded_by=engineer.id,
        original_filename="pending.md",
        media_type="text/markdown",
        file_extension=".md",
        checksum="a" * 64,
        size_bytes=1,
        status=DocumentStatus.PROCESSING,
        storage_path=str(tmp_path / "pending.md"),
    )
    db_session.add(document)
    db_session.commit()

    response = client.delete(f"/api/v1/knowledge/documents/{document.id}")
    assert response.status_code == 503
    assert db_session.get(Document, document.id) is not None
    assert db_session.scalar(
        DocumentChunk.__table__.select().where(DocumentChunk.document_id == document.id)
    ) is None

from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)

from app.rag.chunking import chunk_sections
from app.rag.embeddings import EmbeddingService
from app.rag.parsers import DocumentParseError, ExtractedSection, extract_document
from app.rag.vector_store import ChromaVectorStore, VectorStoreError


def _pdf_with_text(text: str) -> bytes:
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


def test_extracts_text_from_txt_markdown_and_pdf() -> None:
    assert extract_document(b"UTF-8 payment retry notes", ".txt")[0].text == (
        "UTF-8 payment retry notes"
    )

    markdown = extract_document(
        b"# Payment API\n\nRetry 503 responses with an idempotency key.\n\n## Limits\nKeep retry budgets bounded.",
        ".md",
    )
    assert [section.section for section in markdown] == ["Payment API", "Limits"]
    assert "idempotency key" in markdown[0].text

    pdf = extract_document(_pdf_with_text("Connection pool timeout"), ".pdf")
    assert pdf[0].page_number == 1
    assert "Connection pool timeout" in pdf[0].text


@pytest.mark.parametrize(
    ("content", "extension"),
    [(b"   \n", ".txt"), (b"\xff\xfe", ".txt"), (b"%PDF-not-a-pdf", ".pdf")],
)
def test_rejects_empty_or_unreadable_documents(content: bytes, extension: str) -> None:
    with pytest.raises(DocumentParseError):
        extract_document(content, extension)


def test_chunking_preserves_source_and_validates_overlap() -> None:
    source = (
        "Payment requests use idempotency keys and bounded retry budgets.\n\n"
        "Database connections should be returned to the pool after every request."
    )
    chunks = chunk_sections(
        [ExtractedSection(text=source, page_number=2, section="Operations")],
        chunk_size=60,
        overlap=12,
    )

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 60 for chunk in chunks)
    assert all(chunk.page_number == 2 and chunk.section == "Operations" for chunk in chunks)
    assert all(source[chunk.source_start : chunk.source_end] == chunk.text for chunk in chunks)
    with pytest.raises(ValueError, match="smaller than chunk_size"):
        chunk_sections([ExtractedSection(text=source)], chunk_size=50, overlap=50)


def test_real_model_embeddings_and_persistent_chroma_retrieval(tmp_path) -> None:
    model_name = "sentence-transformers/all-MiniLM-L6-v2"
    embeddings = EmbeddingService(model_name, dimension=384, batch_size=2)
    texts = [
        "Payment API 503 failures should use bounded retries and preserve the idempotency key.",
        "Database connection pools should release connections after each request.",
        "Authentication failures often result from expired tokens or incorrect issuer configuration.",
    ]
    vectors = embeddings.embed(texts)
    assert len(vectors) == 3
    assert all(len(vector) == 384 for vector in vectors)

    store = ChromaVectorStore(
        persist_directory=tmp_path / "vectors",
        collection_name="test-knowledge",
        embedding_model=model_name,
        embedding_dimension=384,
    )
    store.upsert(
        ids=["payment", "database", "auth"],
        texts=texts,
        embeddings=vectors,
        metadatas=[
            {"document_id": "doc-payment", "section": "Payment"},
            {"document_id": "doc-database", "section": "Database"},
            {"document_id": "doc-auth", "section": "Authentication"},
        ],
    )

    query = "What should we do about payment gateway 503 errors and retries?"
    results = store.query(embeddings.embed([query])[0], top_k=2)
    assert results[0]["id"] == "payment"
    assert results[0]["metadata"]["document_id"] == "doc-payment"
    assert results[0]["score"] > results[1]["score"]
    assert store.query(
        embeddings.embed([query])[0],
        top_k=2,
        document_id="doc-auth",
    )[0]["id"] == "auth"

    store.delete_document("doc-payment")
    assert store.health()["vector_count"] == 2

    with pytest.raises(VectorStoreError, match="Query vector"):
        store.query([0.0], top_k=1)

    with pytest.raises(VectorStoreError, match="does not match"):
        ChromaVectorStore(
            persist_directory=tmp_path / "vectors",
            collection_name="test-knowledge",
            embedding_model="a-different-model",
            embedding_dimension=384,
        )

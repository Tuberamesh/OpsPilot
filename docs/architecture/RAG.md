# Document Ingestion and Retrieval Architecture

## Scope

Phase 4 provides local document ingestion and semantic retrieval. Phase 5 reuses this same retriever from the Knowledge API, LangGraph investigation workflow, and MCP documentation tool; it does not add another indexing or embedding pipeline. RAG provides source chunks, not a guarantee that a model's interpretation is correct.

## Data Flow

```text
multipart upload
  -> extension/MIME/size and PDF-signature validation
  -> generated UUID storage path + SHA-256 duplicate check
  -> PostgreSQL document row (processing)
  -> PDF/TXT/Markdown text extraction with page/heading provenance
  -> boundary-aware chunks with configurable overlap
  -> CPU embedding batches using sentence-transformers/all-MiniLM-L6-v2
  -> Chroma upsert using UUID chunk IDs
  -> PostgreSQL chunk rows + indexed status

natural-language query (Knowledge API, investigation node, or MCP tool)
  -> same embedding service and model
  -> Chroma cosine query (optional document filter)
  -> PostgreSQL chunk/document join for authoritative text and citations
  -> source chunk IDs and metadata returned to the caller
```

Ingestion runs synchronously in the upload request to keep the initial service lightweight and observable. The Knowledge Base UI reports actual upload transfer progress and waits for the server's processing result; it does not simulate indexing progress.

## Components

- `backend/app/api/routes/knowledge.py`: versioned upload, list, detail, chunk, delete, search, and health endpoints; search delegates to the shared retriever.
- `backend/app/rag/retrieval.py`: common retrieval function used by the Knowledge API, LangGraph, and MCP.
- `backend/app/rag/parsers.py`: PDF extraction with page numbers, UTF-8 text parsing, and Markdown heading extraction.
- `backend/app/rag/chunking.py`: chunks on paragraph, line, sentence, or whitespace boundaries where possible, retaining source offsets, page, and section.
- `backend/app/rag/embeddings.py`: lazily loads one CPU `SentenceTransformer` model and validates vector count, dimension, and finite values.
- `backend/app/rag/vector_store.py`: `VectorStore` interface and persistent Chroma implementation. Chroma uses cosine distance and stores document/source metadata.
- `backend/app/rag/processing.py`: coordinates extraction, batched embedding/index writes, SQL metadata transactions, failure states, and compensating vector cleanup.
- `backend/app/rag/runtime.py`: lazily initializes and caches the configured embedding service and Chroma collection.

## Storage and Consistency

PostgreSQL is authoritative for document metadata, extracted chunk text, order, and citations. The `document_chunks.id` value is also the Chroma record ID. Chroma contains vectors and queryable source metadata; embeddings are not duplicated in PostgreSQL.

Uploads use generated UUID-based paths beneath `UPLOAD_DIRECTORY`; the client filename is reduced to a sanitized display basename. SHA-256 is unique in PostgreSQL, preventing duplicate content. Supported file limits and chunk/retrieval parameters are configured by environment variables.

Indexing writes vectors in batches, then commits chunk rows and the indexed status. If parsing, embedding, vector indexing, or the database transaction fails, the document is marked failed and attempted vector writes are removed. A failed cleanup is logged and included in the document error for manual reconciliation. Deletion removes vectors before database metadata; if the database transaction fails, existing indexed chunks are re-embedded and restored. A local file cleanup failure after logical deletion is returned as an explicit warning.

## Model and Collection Identity

The default model is `sentence-transformers/all-MiniLM-L6-v2`, configured for CPU and 384 dimensions. The same service is used for document and query embeddings. Chroma collection metadata records the configured model identifier and dimension. A mismatch with a non-empty existing collection raises an explicit error; change `CHROMA_COLLECTION_NAME` to create a separate collection rather than mixing models.

The model is loaded lazily, then reused in process memory. Embeddings and vector writes are batch-limited by `EMBEDDING_BATCH_SIZE`; persistent vectors are stored under `CHROMA_PERSIST_DIRECTORY`. Chroma and model inference run locally; only the initial model artifact download contacts the configured model hub.

## Limitations

- Scanned/image-only PDFs are rejected; OCR is not installed or enabled.
- Ingestion is synchronous; an upload request remains open while the model is downloaded/loaded and the file is indexed.
- Document reads, chunks, deletion, and retrieval are owner-scoped for Engineers and
  Viewers; Admins can access all documents. Existing documents without an uploader are
  admin-only. Authentication reduces exposure but does not by itself establish production
  readiness; see [security documentation](../security/SECURITY.md).
- During investigation, evidence IDs and claim grounding are validated separately. The deterministic lexical/causal gate is conservative but is not a general semantic-entailment evaluator; treat model synthesis as advisory.
- Chroma's embedded local persistence is not a distributed/production vector service.
- Synthetic runbooks under `docs/synthetic/` are not automatically inserted; they must be uploaded through the API or UI.

## Verification

`backend/tests/test_rag_components.py` exercises text, Markdown, and generated PDF extraction, chunk provenance, a real model dimension check, persistent Chroma semantic retrieval, metadata filtering, and model mismatch detection. `backend/tests/test_knowledge_api.py` covers upload validation, duplicate handling, API retrieval, search, deletion, and failure recovery with isolated databases and vector collections. `backend/tests/test_investigation_real_model.py` exercises the shared retrieval path with the actual configured embedding model and a temporary Chroma collection during a real local Qwen investigation.

Phase 6 adds a synthetic evaluation dataset and a runner that calculates retrieval
precision, recall, and mean reciprocal rank from supplied ranked document IDs. The runner
does not query Chroma or infer retrieval quality from embedding cosine scores; a prediction
file must contain actual observed results for its metrics to describe a retriever run.
Embedding model, dimension, collection identity, chunking, and retrieval settings were not
changed, so existing indexed documents remain compatible. No real-model or retrieval
performance score is claimed without an available local Qwen/vector run.

from collections.abc import Sequence
import math
from pathlib import Path
from typing import Any, Protocol

import chromadb
from chromadb.errors import ChromaError


class VectorStoreError(RuntimeError):
    pass


class VectorStore(Protocol):
    def upsert(
        self,
        ids: Sequence[str],
        texts: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None: ...

    def query(
        self,
        embedding: Sequence[float],
        *,
        top_k: int,
        document_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def delete_document(self, document_id: str) -> None: ...

    def health(self) -> dict[str, int | str]: ...

    def delete_orphaned_documents(self, valid_document_ids: set[str]) -> int: ...


class ChromaVectorStore:
    def __init__(
        self,
        persist_directory: Path,
        collection_name: str,
        embedding_model: str,
        embedding_dimension: int,
    ) -> None:
        self.embedding_model = embedding_model
        self.embedding_dimension = embedding_dimension
        try:
            persist_directory.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(persist_directory))
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={
                    "hnsw:space": "cosine",
                    "embedding_model": self.embedding_model,
                    "embedding_dimension": self.embedding_dimension,
                },
            )
            self._verify_collection_identity()
        except VectorStoreError:
            raise
        except Exception as error:
            raise VectorStoreError("ChromaDB collection could not be initialized.") from error

    def _verify_collection_identity(self) -> None:
        metadata = self._collection.metadata or {}
        configured = {
            "embedding_model": self.embedding_model,
            "embedding_dimension": self.embedding_dimension,
        }
        missing = [key for key in configured if key not in metadata]
        if missing:
            if self._collection.count() == 0:
                self._collection.modify(metadata={**metadata, **configured, "hnsw:space": "cosine"})
                return
            raise VectorStoreError(
                "Existing vector collection has no embedding identity metadata. "
                "Use a new collection name rather than reusing unknown vectors."
            )
        mismatch = [
            key for key, value in configured.items() if metadata.get(key) != value
        ]
        if mismatch:
            raise VectorStoreError(
                "Configured embedding model or dimension does not match the existing collection."
            )
        if metadata.get("hnsw:space") != "cosine":
            if self._collection.count() == 0:
                self._collection.modify(metadata={**metadata, "hnsw:space": "cosine"})
                return
            raise VectorStoreError(
                "Existing vector collection does not use cosine distance. "
                "Use a new collection name rather than mixing distance metrics."
            )

    def upsert(
        self,
        ids: Sequence[str],
        texts: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        if not (len(ids) == len(texts) == len(embeddings) == len(metadatas)):
            raise ValueError("Vector IDs, texts, embeddings, and metadata must have equal lengths.")
        if any(
            len(vector) != self.embedding_dimension
            or any(not math.isfinite(value) for value in vector)
            for vector in embeddings
        ):
            raise VectorStoreError("Vector dimensions or values do not match the configured collection.")
        try:
            self._collection.upsert(
                ids=list(ids),
                documents=list(texts),
                embeddings=[list(vector) for vector in embeddings],
                metadatas=[dict(metadata) for metadata in metadatas],
            )
        except Exception as error:
            raise VectorStoreError("Chunks could not be indexed in ChromaDB.") from error

    def query(
        self,
        embedding: Sequence[float],
        *,
        top_k: int,
        document_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if len(embedding) != self.embedding_dimension or any(
            not math.isfinite(value) for value in embedding
        ):
            raise VectorStoreError("Query vector does not match the configured collection.")
        filters = []
        if document_id:
            filters.append({"document_id": document_id})
        if owner_id:
            filters.append({"uploaded_by": owner_id})
        where = (
            filters[0]
            if len(filters) == 1
            else {"$and": filters}
            if filters
            else None
        )
        try:
            result = self._collection.query(
                query_embeddings=[list(embedding)],
                n_results=top_k,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as error:
            raise VectorStoreError("Semantic search failed in ChromaDB.") from error

        ids = result["ids"][0]
        documents = result["documents"][0] if result["documents"] else []
        metadatas = result["metadatas"][0] if result["metadatas"] else []
        distances = result["distances"][0] if result["distances"] else []
        return [
            {
                "id": chunk_id,
                "text": documents[index],
                "metadata": metadatas[index] or {},
                "score": 1.0 - float(distances[index]),
            }
            for index, chunk_id in enumerate(ids)
            if index < len(documents) and index < len(metadatas) and index < len(distances)
        ]

    def delete_document(self, document_id: str) -> None:
        try:
            self._collection.delete(where={"document_id": document_id})
        except Exception as error:
            raise VectorStoreError("Document vectors could not be deleted.") from error

    def health(self) -> dict[str, int | str]:
        try:
            return {
                "status": "healthy",
                "vector_count": self._collection.count(),
            }
        except ChromaError as error:
            raise VectorStoreError("ChromaDB collection health check failed.") from error

    def delete_orphaned_documents(self, valid_document_ids: set[str]) -> int:
        try:
            existing = self._collection.get(include=["metadatas"])
            orphan_ids = [
                chunk_id
                for chunk_id, metadata in zip(
                    existing["ids"],
                    existing["metadatas"] or [],
                    strict=True,
                )
                if (metadata or {}).get("document_id") not in valid_document_ids
            ]
            if orphan_ids:
                self._collection.delete(ids=orphan_ids)
            return len(orphan_ids)
        except Exception as error:
            raise VectorStoreError("Orphaned vector cleanup failed.") from error

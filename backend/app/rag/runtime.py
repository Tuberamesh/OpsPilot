from functools import lru_cache

from app.core.config import get_settings
from app.rag.embeddings import EmbeddingService
from app.rag.vector_store import ChromaVectorStore


@lru_cache
def get_embedding_service() -> EmbeddingService:
    settings = get_settings()
    return EmbeddingService(
        model_name=settings.embedding_model,
        dimension=settings.embedding_dimension,
        batch_size=settings.embedding_batch_size,
    )


@lru_cache
def get_vector_store() -> ChromaVectorStore:
    settings = get_settings()
    return ChromaVectorStore(
        persist_directory=settings.resolve_path(settings.chroma_persist_directory),
        collection_name=settings.chroma_collection_name,
        embedding_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
    )

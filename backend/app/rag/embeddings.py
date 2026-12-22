from __future__ import annotations

import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


class EmbeddingError(RuntimeError):
    pass


class EmbeddingService:
    def __init__(
        self,
        model_name: str,
        dimension: int,
        batch_size: int,
    ) -> None:
        self.model_name = model_name
        self.dimension = dimension
        self.batch_size = batch_size
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise EmbeddingError("Embedding input cannot contain empty text.")

        try:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.model_name, device="cpu")
                vectors = self._model.encode(
                    texts,
                    batch_size=self.batch_size,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
        except Exception as error:
            raise EmbeddingError("The configured embedding model could not generate vectors.") from error

        import numpy as np

        result = np.asarray(vectors, dtype=np.float32)
        if result.shape != (len(texts), self.dimension):
            raise EmbeddingError(
                f"Embedding model returned shape {result.shape}; "
                f"expected ({len(texts)}, {self.dimension})."
            )
        if not np.isfinite(result).all():
            raise EmbeddingError("Embedding model returned non-finite values.")
        return result.tolist()

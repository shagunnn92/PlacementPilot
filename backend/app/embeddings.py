"""Swappable interface and local Sentence Transformers embedding client."""

import os
from functools import lru_cache
from threading import Lock
from typing import Protocol

EMBEDDING_DIMENSION = 384
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class EmbeddingError(RuntimeError):
    """An embedding model failed to load or returned unusable vectors."""


class EmbeddingClient(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one normalized vector for each input text."""


class LocalSentenceTransformer:
    """Load one small public model locally; weights download on first use."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None
        self._load_lock = Lock()

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._load_lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(self.model_name)
                if model.get_sentence_embedding_dimension() != EMBEDDING_DIMENSION:
                    raise EmbeddingError(
                        "The configured model must return 384 dimensions to match the database column"
                    )
                self._model = model
                return model
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError("Could not load the local embedding model") from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            model = self._load_model()
            values = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
            return [[float(value) for value in row] for row in values]
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError("The local embedding model could not encode the text") from exc


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    model_name = os.getenv("EMBEDDING_MODEL", DEFAULT_MODEL)
    return LocalSentenceTransformer(model_name)


def provide_embedding_client() -> EmbeddingClient:
    """Return a lightweight wrapper; it loads model weights only for valid text."""
    return get_embedding_client()

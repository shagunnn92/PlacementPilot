"""Swappable interface and local FastEmbed embedding client."""

import math
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Protocol

EMBEDDING_DIMENSION = 384
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class EmbeddingError(RuntimeError):
    """An embedding model failed to load or returned unusable vectors."""


class EmbeddingClient(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one normalized vector for each input text."""


class LocalFastEmbed:
    """Load a compact ONNX model locally; weights download on first use."""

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
                from fastembed import TextEmbedding

                cache_dir = os.getenv("EMBEDDING_CACHE_DIR") or str(
                    Path(tempfile.gettempdir()) / "placementpilot-fastembed"
                )
                model = TextEmbedding(model_name=self.model_name, cache_dir=cache_dir)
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
            vectors = []
            for row in model.embed(texts):
                vector = [float(value) for value in row]
                if len(vector) != EMBEDDING_DIMENSION:
                    raise EmbeddingError(
                        "The configured model must return 384 dimensions to match the database column"
                    )
                norm = math.sqrt(sum(value * value for value in vector))
                if not norm or not math.isfinite(norm):
                    raise EmbeddingError("The embedding model returned an invalid vector")
                vectors.append([value / norm for value in vector])
            if len(vectors) != len(texts):
                raise EmbeddingError("The embedding model returned an unexpected number of vectors")
            return vectors
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError("The local embedding model could not encode the text") from exc


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    model_name = os.getenv("EMBEDDING_MODEL", DEFAULT_MODEL)
    return LocalFastEmbed(model_name)


def provide_embedding_client() -> EmbeddingClient:
    """Return a lightweight wrapper; it loads model weights only for valid text."""
    return get_embedding_client()

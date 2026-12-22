"""Model örneğini süreç (process) boyunca tek sefer yükler."""

from __future__ import annotations

import threading
from pathlib import Path

from app.core.config import get_settings
from app.ml.classifier import RequestClassifier

_classifier: RequestClassifier | None = None
_lock = threading.Lock()


def init_classifier(path: Path | None = None) -> RequestClassifier:
    global _classifier
    with _lock:
        if _classifier is None:
            _classifier = RequestClassifier.load_or_train(path or get_settings().ml_model_path)
        return _classifier


def loaded_classifier() -> RequestClassifier | None:
    """Sağlık kontrolü için: yüklenmemişse eğitimi tetiklemez."""
    return _classifier


def get_classifier() -> RequestClassifier:
    """FastAPI dependency."""
    return _classifier or init_classifier()

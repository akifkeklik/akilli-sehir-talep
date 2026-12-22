"""Türkçe talep sınıflandırma ve öncelik skorlama.

Hibrit yaklaşım:
  1. Birim tahmini  : TF-IDF (kelime 1-2 gram + karakter 3-5 gram) + LogisticRegression
  2. Öncelik tahmini: Aynı özellik çıkarımı + ayrı bir LogisticRegression
  3. Güvenlik kuralları: "patladı", "yangın", "yaralılar var" gibi ifadeler önceliği
     yukarı çeker (asla aşağı çekmez). Küçük veri setinde can güvenliği riskini
     yalnızca modele bırakmamak için bilinçli bir tasarım tercihidir.

Karakter n-gram'ları Türkçenin eklemeli yapısı için seçildi: "borusu", "borular",
"borumuz" gibi biçimler ortak "bor" parçaları üzerinden eşleşir.
Tamamen lokal çalışır; dış API çağrısı yoktur.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline

from app.ml.training_data import TRAINING_SAMPLES, TrainingSample
from app.models.enums import PRIORITY_ORDER, RequestPriority

logger = logging.getLogger(__name__)

ARTIFACT_VERSION = 1


def normalize_tr(text: str) -> str:
    """Türkçeye uygun küçük harfe çevirme ve sadeleştirme.

    Python'un str.lower() metodu "I" -> "i" yapar; Türkçede doğrusu "I" -> "ı",
    "İ" -> "i" dir.
    """
    text = text.replace("I", "ı").replace("İ", "i").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# (regex, öncelik, açıklama) — normalize edilmiş metin üzerinde aranır.
PRIORITY_RULES: list[tuple[re.Pattern[str], RequestPriority, str]] = [
    (re.compile(p), prio, label)
    for p, prio, label in [
        (r"patla", RequestPriority.URGENT, "patlama"),
        (r"yangın|alev", RequestPriority.URGENT, "yangın"),
        (r"gaz kokusu|gaz kaçağı", RequestPriority.URGENT, "gaz kaçağı"),
        (r"yaralılar|yaralı var|yaralandı", RequestPriority.URGENT, "yaralanma"),
        (r"elektrik (kaçağı|çarp)", RequestPriority.URGENT, "elektrik tehlikesi"),
        (r"(duvar|bina|tavan|çatı|yol)\w* (çöktü|çökmek|yıkıl)", RequestPriority.URGENT, "çökme riski"),
        (r"göçük|göçtü", RequestPriority.URGENT, "göçük"),
        (r"su bast|suyu bast|su basmış", RequestPriority.URGENT, "su baskını"),
        (r"can güvenliği", RequestPriority.URGENT, "can güvenliği"),
        (r"kimyasal atık|tıbbi atık", RequestPriority.URGENT, "tehlikeli atık"),
        (r"siber saldırı|veri sızıntısı|herkese açık", RequestPriority.URGENT, "bilgi güvenliği"),
        (r"\bacil\b", RequestPriority.HIGH, "acil ifadesi"),
        (r"tehlike|tehlikeli", RequestPriority.HIGH, "tehlike"),
        (r"çocuklar? (yaralan|düş)", RequestPriority.HIGH, "çocuk güvenliği"),
    ]
]


@dataclass(frozen=True, slots=True)
class Prediction:
    department_code: str
    confidence: float
    priority: RequestPriority
    priority_confidence: float
    priority_source: str  # "model" | "rule"
    matched_rule: str | None
    alternatives: list[tuple[str, float]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    n_samples: int
    folds: int
    department_accuracy: float
    priority_accuracy: float
    department_labels: list[str]
    department_confusion: list[list[int]]
    department_report: str


def _build_pipeline() -> Pipeline:
    features = FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(preprocessor=normalize_tr, ngram_range=(1, 2), sublinear_tf=True),
            ),
            (
                "char",
                TfidfVectorizer(
                    preprocessor=normalize_tr, analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
                ),
            ),
        ]
    )
    # scikit-learn 1.10+: düzenlileştirme gücü `alpha` ile verilir (alpha = 1 / C).
    model = LogisticRegression(alpha=0.1, max_iter=3000, class_weight="balanced", random_state=42)
    return Pipeline([("features", features), ("clf", model)])


def apply_priority_rules(text: str) -> tuple[RequestPriority | None, str | None]:
    """Eşleşen en yüksek öncelikli kuralı döndürür."""
    normalized = normalize_tr(text)
    best: tuple[RequestPriority | None, str | None] = (None, None)
    for pattern, priority, label in PRIORITY_RULES:
        if pattern.search(normalized):
            if best[0] is None or PRIORITY_ORDER[priority] > PRIORITY_ORDER[best[0]]:
                best = (priority, label)
    return best


class RequestClassifier:
    """Birim + öncelik tahmini yapan, kaydedilip yüklenebilen model sarmalayıcısı."""

    def __init__(self, department_model: Pipeline, priority_model: Pipeline, metadata: dict[str, Any]) -> None:
        self._department_model = department_model
        self._priority_model = priority_model
        self.metadata = metadata

    # --- Eğitim / değerlendirme ---------------------------------------------
    @classmethod
    def train(cls, samples: Sequence[TrainingSample] = TRAINING_SAMPLES) -> RequestClassifier:
        texts = [s.text for s in samples]
        department_model = _build_pipeline().fit(texts, [s.department for s in samples])
        priority_model = _build_pipeline().fit(texts, [s.priority for s in samples])
        metadata = {
            "artifact_version": ARTIFACT_VERSION,
            "sklearn_version": sklearn.__version__,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "n_samples": len(samples),
            "departments": sorted({s.department for s in samples}),
        }
        return cls(department_model, priority_model, metadata)

    @staticmethod
    def evaluate(samples: Sequence[TrainingSample] = TRAINING_SAMPLES, folds: int = 5) -> EvaluationReport:
        """Stratified K-Fold çapraz doğrulama. Küçük veri setinde tek bir train/test
        bölmesinden daha güvenilir bir doğruluk tahmini verir."""
        texts = [s.text for s in samples]
        y_dept = [s.department for s in samples]
        y_prio = [s.priority for s in samples]
        cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=42)
        dept_pred = cross_val_predict(_build_pipeline(), texts, y_dept, cv=cv)
        prio_pred = cross_val_predict(_build_pipeline(), texts, y_prio, cv=cv)
        labels = sorted(set(y_dept))
        return EvaluationReport(
            n_samples=len(samples),
            folds=folds,
            department_accuracy=float(accuracy_score(y_dept, dept_pred)),
            priority_accuracy=float(accuracy_score(y_prio, prio_pred)),
            department_labels=labels,
            department_confusion=confusion_matrix(y_dept, dept_pred, labels=labels).tolist(),
            department_report=str(classification_report(y_dept, dept_pred, labels=labels, zero_division=0)),
        )

    # --- Tahmin --------------------------------------------------------------
    def predict(self, text: str) -> Prediction:
        dept_proba: np.ndarray = self._department_model.predict_proba([text])[0]
        dept_classes = self._department_model.classes_
        order = np.argsort(dept_proba)[::-1]

        prio_proba: np.ndarray = self._priority_model.predict_proba([text])[0]
        prio_classes = self._priority_model.classes_
        best_prio = int(np.argmax(prio_proba))
        model_priority = RequestPriority(str(prio_classes[best_prio]))

        rule_priority, rule_label = apply_priority_rules(text)
        if rule_priority is not None and PRIORITY_ORDER[rule_priority] > PRIORITY_ORDER[model_priority]:
            priority, source, matched = rule_priority, "rule", rule_label
        else:
            priority, source, matched = model_priority, "model", None

        return Prediction(
            department_code=str(dept_classes[order[0]]),
            confidence=float(dept_proba[order[0]]),
            priority=priority,
            priority_confidence=float(prio_proba[best_prio]),
            priority_source=source,
            matched_rule=matched,
            alternatives=[(str(dept_classes[i]), float(dept_proba[i])) for i in order[:3]],
        )

    # --- Kalıcılık -----------------------------------------------------------
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "department_model": self._department_model,
                "priority_model": self._priority_model,
                "metadata": self.metadata,
            },
            path,
        )

    @classmethod
    def load(cls, path: Path) -> RequestClassifier:
        # Not: joblib/pickle dosyaları yalnızca güvenilen kaynaktan yüklenmelidir.
        payload = joblib.load(path)
        metadata: dict[str, Any] = payload["metadata"]
        if metadata.get("artifact_version") != ARTIFACT_VERSION:
            raise ValueError("Model dosyası sürümü uyumsuz.")
        if metadata.get("sklearn_version") != sklearn.__version__:
            raise ValueError("Model farklı bir scikit-learn sürümüyle eğitilmiş.")
        return cls(payload["department_model"], payload["priority_model"], metadata)

    @classmethod
    def load_or_train(cls, path: Path) -> RequestClassifier:
        if path.exists():
            try:
                return cls.load(path)
            except Exception as exc:  # bozuk / uyumsuz dosya -> yeniden eğit
                logger.warning("Model yüklenemedi (%s); yeniden eğitiliyor.", exc)
        classifier = cls.train()
        classifier.save(path)
        logger.info("Model eğitildi ve kaydedildi: %s", path)
        return classifier

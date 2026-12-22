from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.ml.classifier import RequestClassifier, apply_priority_rules, normalize_tr
from app.ml.training_data import TRAINING_SAMPLES
from app.models.enums import RequestPriority


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("su borusu patladı", "KOSKI"),
        ("Evimize iki gündür su gelmiyor", "KOSKI"),
        ("otobüs gecikti", "ULASIM"),
        ("Kavşaktaki trafik lambası çalışmıyor", "ULASIM"),
        ("Fırın eksik gramajlı ekmek satıyor", "ZABITA"),
        ("Çöpler toplanmadı, sokak çok kötü kokuyor", "CEVRE"),
        ("Parktaki ağaç devrildi", "PARK_BAHCE"),
        ("Belediyenin web sitesi açılmıyor", "BILGI_ISLEM"),
    ],
)
def test_department_predictions(classifier: RequestClassifier, text: str, expected: str) -> None:
    prediction = classifier.predict(text)
    assert prediction.department_code == expected
    assert 0.0 < prediction.confidence <= 1.0
    assert prediction.alternatives[0][0] == expected
    assert len(prediction.alternatives) == 3


def test_urgent_rule_escalates_priority(classifier: RequestClassifier) -> None:
    prediction = classifier.predict("Caddede su borusu patladı")
    assert prediction.priority == RequestPriority.URGENT


def test_low_priority_example(classifier: RequestClassifier) -> None:
    prediction = classifier.predict("Mahallemize yeni bir otobüs hattı açılmasını istiyoruz")
    assert prediction.priority in {RequestPriority.LOW, RequestPriority.MEDIUM}


def test_rules_never_lower_priority() -> None:
    assert apply_priority_rules("Parkta yangın çıktı") == (RequestPriority.URGENT, "yangın")
    assert apply_priority_rules("Çim biçilmedi") == (None, None)


def test_turkish_normalization() -> None:
    assert normalize_tr("IŞIK  İSTANBUL!") == "ışık istanbul"


def test_cross_validated_accuracy_above_baseline() -> None:
    """6 sınıfta rastgele tahmin ~%17'dir; model belirgin şekilde üstünde olmalı."""
    report = RequestClassifier.evaluate(TRAINING_SAMPLES, folds=5)
    assert report.n_samples >= 120
    assert report.department_accuracy >= 0.65


def test_dataset_is_balanced() -> None:
    counts: dict[str, int] = {}
    for sample in TRAINING_SAMPLES:
        counts[sample.department] = counts.get(sample.department, 0) + 1
    assert len(counts) == 6
    assert all(count >= 20 for count in counts.values())


def test_model_save_and_load_roundtrip(classifier: RequestClassifier, tmp_path) -> None:
    path = tmp_path / "model.joblib"
    classifier.save(path)
    loaded = RequestClassifier.load(path)
    text = "Kanalizasyon taştı"
    assert loaded.predict(text).department_code == classifier.predict(text).department_code


def test_predict_endpoint(client: TestClient, citizen: dict[str, str]) -> None:
    response = client.post("/api/v1/ml/predict", json={"text": "Sokakta su borusu patladı"}, headers=citizen)
    assert response.status_code == 200
    body = response.json()
    assert body["department"]["code"] == "KOSKI"
    assert body["priority"] == "URGENT"
    assert body["priority_source"] in {"model", "rule"}
    assert isinstance(body["low_confidence"], bool)
    assert len(body["alternatives"]) == 3


def test_predict_endpoint_requires_auth(client: TestClient) -> None:
    assert client.post("/api/v1/ml/predict", json={"text": "Sokakta su borusu patladı"}).status_code == 401


def test_predict_endpoint_validates_length(client: TestClient, citizen: dict[str, str]) -> None:
    assert client.post("/api/v1/ml/predict", json={"text": "kısa"}, headers=citizen).status_code == 422

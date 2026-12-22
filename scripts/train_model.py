"""Modeli eğitir, çapraz doğrulama sonuçlarını yazdırır ve kaydeder.

Çalıştırma (proje kökünden):  python -m scripts.train_model
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from app.core.config import get_settings
from app.ml.classifier import RequestClassifier
from app.ml.training_data import TRAINING_SAMPLES


def _print_confusion(labels: list[str], matrix: list[list[int]]) -> None:
    short = [label[:6] for label in labels]
    width = max(len(label) for label in labels) + 2
    print("Karışıklık matrisi (satır = gerçek, sütun = tahmin):")
    print(" " * width + "".join(f"{s:>8}" for s in short))
    for label, row in zip(labels, matrix, strict=True):
        print(f"{label:<{width}}" + "".join(f"{v:>8}" for v in row))


def main() -> int:
    parser = argparse.ArgumentParser(description="AkilliSehirTalep sınıflandırma modelini eğitir.")
    parser.add_argument("--folds", type=int, default=5, help="Çapraz doğrulama kat sayısı")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    settings = get_settings()
    print(f"Örnek sayısı: {len(TRAINING_SAMPLES)}")
    print("Birim dağılımı:", dict(Counter(s.department for s in TRAINING_SAMPLES)))
    print("Öncelik dağılımı:", dict(Counter(s.priority for s in TRAINING_SAMPLES)))
    print()

    report = RequestClassifier.evaluate(TRAINING_SAMPLES, folds=args.folds)
    print(f"== {report.folds}-kat çapraz doğrulama ==")
    print(f"Birim doğruluğu (accuracy)   : {report.department_accuracy:.3f}")
    print(f"Öncelik doğruluğu (accuracy) : {report.priority_accuracy:.3f}  (kural katmanı hariç, saf model)")
    print()
    print(report.department_report)
    _print_confusion(report.department_labels, report.department_confusion)
    print()

    classifier = RequestClassifier.train(TRAINING_SAMPLES)
    classifier.save(settings.ml_model_path)
    print(f"Model tüm veriyle eğitildi ve kaydedildi: {settings.ml_model_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

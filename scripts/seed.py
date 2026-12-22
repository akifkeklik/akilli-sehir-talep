"""Tabloları oluşturur ve demo verisini yükler (idempotent).

Çalıştırma (proje kökünden):  python -m scripts.seed
"""

from __future__ import annotations

import sys

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.seed import DEMO_USERS, seed_all
from app.db.session import SessionLocal, init_db
from app.ml.registry import init_classifier
from app.models import CitizenRequest, Department, RequestLog, User


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    init_db()
    classifier = init_classifier(get_settings().ml_model_path)
    with SessionLocal() as session:
        created = seed_all(session, classifier)
        counts = {
            "birim": session.scalar(select(func.count(Department.id))),
            "kullanıcı": session.scalar(select(func.count(User.id))),
            "talep": session.scalar(select(func.count(CitizenRequest.id))),
            "log": session.scalar(select(func.count(RequestLog.id))),
        }
    print(f"Yeni eklenen talep: {created}")
    print("Veritabanı:", counts)
    print("\nDemo hesaplar (yalnızca yerel demo içindir):")
    for user in DEMO_USERS:
        dept = f" [{user.department_code}]" if user.department_code else ""
        print(f"  {user.role.value:<8} {user.email:<34} {user.password}{dept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

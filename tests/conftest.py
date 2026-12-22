"""Test altyapısı.

Testler gerçek uygulama veritabanına dokunmaz: ortam değişkenleri `app` import edilmeden
ÖNCE geçici bir klasöre yönlendirilir. Her test temiz tablolarla başlar.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator

_TMP_DIR = tempfile.mkdtemp(prefix="akillisehir-test-")
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": f"sqlite:///{_TMP_DIR}/test.db".replace("\\", "/"),
        "JWT_SECRET_KEY": "test-only-secret-key-0123456789-abcdefghij",
        "BCRYPT_ROUNDS": "4",  # testlerde hız için düşük maliyet
        "ML_MODEL_PATH": os.path.join(_TMP_DIR, "model.joblib"),
        "SEED_ON_STARTUP": "false",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.rate_limit import reset_all_limiters  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import seed_reference_data  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.classifier import RequestClassifier  # noqa: E402
from app.ml.registry import init_classifier  # noqa: E402

PASSWORDS = {
    "admin@akillisehir.demo": "Admin123!",
    "koski.personel@akillisehir.demo": "Personel123!",
    "ulasim.personel@akillisehir.demo": "Personel123!",
    "vatandas1@akillisehir.demo": "Vatandas123!",
    "vatandas2@akillisehir.demo": "Vatandas123!",
}


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    engine.dispose()
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def classifier() -> RequestClassifier:
    return init_classifier()


@pytest.fixture(autouse=True)
def _fresh_database(classifier: RequestClassifier) -> Iterator[None]:
    import app.models  # noqa: F401

    # Hız için create_all; migration'ların modellerle uyumu test_migrations.py'de ayrıca doğrulanır.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        seed_reference_data(session)
    reset_all_limiters()  # her test hız sınırı sayaçları sıfırken başlar
    yield


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def client_no_raise() -> Iterator[TestClient]:
    """Sunucu hatalarını exception yerine HTTP 500 yanıtı olarak döndürür."""
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def auth_headers(client: TestClient, email: str, password: str | None = None) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password or PASSWORDS[email]})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def citizen(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "vatandas1@akillisehir.demo")


@pytest.fixture
def citizen2(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "vatandas2@akillisehir.demo")


@pytest.fixture
def koski_staff(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "koski.personel@akillisehir.demo")


@pytest.fixture
def ulasim_staff(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "ulasim.personel@akillisehir.demo")


@pytest.fixture
def admin(client: TestClient) -> dict[str, str]:
    return auth_headers(client, "admin@akillisehir.demo")


WATER_REQUEST = {
    "title": "Sokağımızda su borusu patladı",
    "description": "Sabahtan beri cadde su altında, araçlar geçemiyor.",
    "district": "Selçuklu",
    "neighborhood": "Yazır",
}

BUS_REQUEST = {
    "title": "Otobüs her gün gecikiyor",
    "description": "Sabah seferindeki otobüs yirmi dakika geç geliyor, işe geç kalıyoruz.",
    "district": "Meram",
    "neighborhood": "Havzan",
}


def create_request(client: TestClient, headers: dict[str, str], payload: dict[str, str] | None = None) -> dict:
    response = client.post("/api/v1/requests", json=payload or WATER_REQUEST, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()

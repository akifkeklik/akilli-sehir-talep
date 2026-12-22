"""Demo seed verisi. Tüm kişiler ve talepler SAHTEDİR; gerçek kişi/kurumla ilgisi yoktur.

Idempotent: tekrar çalıştırıldığında mevcut kayıtları çoğaltmaz.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import utcnow
from app.ml.classifier import RequestClassifier
from app.models.department import Department
from app.models.enums import RequestStatus, UserRole
from app.models.user import User
from app.repositories import DepartmentRepository, RequestLogRepository, RequestRepository, UserRepository
from app.schemas.request import RequestCreate
from app.services.classification_service import ClassificationService
from app.services.request_service import RequestService

logger = logging.getLogger(__name__)

DEPARTMENTS: list[tuple[str, str]] = [
    ("KOSKI", "Su ve Kanalizasyon Hizmetleri"),
    ("ULASIM", "Ulaşım Hizmetleri"),
    ("ZABITA", "Zabıta"),
    ("CEVRE", "Çevre Koruma ve Temizlik"),
    ("PARK_BAHCE", "Park ve Bahçeler"),
    ("BILGI_ISLEM", "Bilgi İşlem ve Akıllı Şehir"),
]


@dataclass(frozen=True)
class DemoUser:
    full_name: str
    email: str
    password: str
    role: UserRole
    department_code: str | None = None


DEMO_USERS: list[DemoUser] = [
    DemoUser("Demo Yönetici", "admin@akillisehir.demo", "Admin123!", UserRole.ADMIN),
    DemoUser("Ayşe Personel", "koski.personel@akillisehir.demo", "Personel123!", UserRole.STAFF, "KOSKI"),
    DemoUser("Murat Personel", "ulasim.personel@akillisehir.demo", "Personel123!", UserRole.STAFF, "ULASIM"),
    DemoUser("Mehmet Vatandaş", "vatandas1@akillisehir.demo", "Vatandas123!", UserRole.CITIZEN),
    DemoUser("Zeynep Vatandaş", "vatandas2@akillisehir.demo", "Vatandas123!", UserRole.CITIZEN),
]

V1 = "vatandas1@akillisehir.demo"
V2 = "vatandas2@akillisehir.demo"


@dataclass(frozen=True)
class DemoRequest:
    citizen_email: str
    title: str
    description: str
    district: str
    neighborhood: str
    days_ago: int
    transitions: list[tuple[RequestStatus, str]] = field(default_factory=list)


IP, RS, RJ = RequestStatus.IN_PROGRESS, RequestStatus.RESOLVED, RequestStatus.REJECTED

# Eğitim setindeki cümlelerden FARKLI ifadeler: modelin genelleme yeteneğini gösterir.
DEMO_REQUESTS: list[DemoRequest] = [
    DemoRequest(V1, "Caddede su borusu patladı", "Sabah saatlerinden beri ana caddede su borusu patlamış durumda, yol tamamen su altında kaldı.", "Selçuklu", "Yazır", 12,
                [(IP, "Arıza ekibi bölgeye yönlendirildi."), (RS, "Boru değiştirildi, su verildi.")]),
    DemoRequest(V2, "Mahallede iki gündür su yok", "Pazartesiden beri evlerimize su gelmiyor, herhangi bir kesinti duyurusu da görmedik.", "Meram", "Havzan", 9,
                [(IP, "Hat taraması başlatıldı.")]),
    DemoRequest(V1, "Kanalizasyon taşması", "Sokağın sonundaki kanalizasyon taştı, pis su bahçelere doğru akıyor ve çok kötü kokuyor.", "Karatay", "Fetih", 3),
    DemoRequest(V2, "Sabah otobüsü sürekli gecikiyor", "Sabah 07:30 seferi her gün en az yirmi dakika geç geliyor, öğrenciler derse geç kalıyor.", "Selçuklu", "Bosna Hersek", 8,
                [(IP, "Hat sorumlusuna iletildi, sefer saatleri inceleniyor.")]),
    DemoRequest(V1, "Kavşaktaki trafik lambası yanmıyor", "Ana kavşaktaki trafik lambaları dünden beri çalışmıyor, araçlar birbirine giriyor.", "Meram", "Yaka", 6,
                [(IP, "Sinyalizasyon ekibi yönlendirildi."), (RS, "Kontrol kartı değiştirildi, lambalar çalışıyor.")]),
    DemoRequest(V2, "Durak camları kırılmış", "Okul önündeki otobüs durağının camları kırık, yağmurda bekleyecek yer kalmadı.", "Karatay", "Akabe", 2),
    DemoRequest(V1, "Fırında eksik gramajlı ekmek", "Mahalledeki fırın ekmekleri belirtilen gramajın oldukça altında satıyor.", "Selçuklu", "Sille", 10,
                [(IP, "Zabıta ekibi denetim planına aldı.")]),
    DemoRequest(V2, "Gece inşaat gürültüsü", "Karşıdaki inşaatta gece yarısından sonra da çalışılıyor, gürültüden uyuyamıyoruz.", "Meram", "Lalebahçe", 7,
                [(RJ, "Yapılan denetimde çalışmanın izinli saatlerde yapıldığı tespit edildi.")]),
    DemoRequest(V1, "Çöpler günlerdir alınmıyor", "Sokağımızdaki çöpler dört gündür toplanmadı, konteynerler taştı ve koku çok fazla.", "Karatay", "Fetih", 5,
                [(IP, "Temizlik ekibine iletildi."), (RS, "Bölgedeki çöpler toplandı, güzergah güncellendi.")]),
    DemoRequest(V2, "Boş arsaya moloz dökülüyor", "Evimizin yanındaki boş arsaya her gece kamyonlarla inşaat molozu dökülüyor.", "Selçuklu", "Yazır", 4),
    DemoRequest(V1, "Parkta ağaç devrildi", "Dün akşamki fırtınada parktaki büyük ağaç devrildi, yürüyüş yolunu kapattı.", "Meram", "Havzan", 1,
                [(IP, "Park ekibi kesim için yönlendirildi.")]),
    DemoRequest(V2, "Çocuk parkındaki salıncaklar kırık", "Parktaki iki salıncağın zinciri kopmuş, çocuklar düşüp yaralanabilir.", "Karatay", "Akabe", 3),
    DemoRequest(V1, "E-belediye ödeme sayfası açılmıyor", "Su ve emlak borcumu ödemek istiyorum ama online ödeme sayfası sürekli hata veriyor.", "Selçuklu", "Bosna Hersek", 11,
                [(IP, "Ödeme altyapısı sağlayıcısıyla görüşülüyor."), (RS, "Sertifika yenilendi, ödeme sayfası çalışıyor.")]),
    DemoRequest(V2, "Mobil uygulamaya giriş yapamıyorum", "Güncellemeden sonra mobil uygulamada şifremi doğru girmeme rağmen giriş yapılamıyor.", "Meram", "Yaka", 2),
    DemoRequest(V1, "Yolda derin çukur var", "Bulvar üzerinde asfalt çökmüş, derin bir çukur oluşmuş; iki araç lastiği patladı.", "Karatay", "Fetih", 6),
    DemoRequest(V2, "Su faturası çok yüksek geldi", "Bu ayki su faturam önceki aylara göre üç kat fazla geldi, sayacın kontrol edilmesini istiyorum.", "Selçuklu", "Sille", 13,
                [(IP, "Sayaç okuma kontrolü planlandı."), (RJ, "Sayaç kontrol edildi, okuma doğru; tesisatta iç kaçak olabilir.")]),
    DemoRequest(V1, "Markette tarihi geçmiş ürünler", "Mahalledeki markette son kullanma tarihi geçmiş süt ve peynir satılıyor.", "Meram", "Lalebahçe", 1),
    DemoRequest(V2, "Parktaki ücretsiz internet çalışmıyor", "Parktaki kablosuz internet ağına bağlanılıyor ama internet erişimi yok.", "Karatay", "Akabe", 0),
]


def seed_reference_data(session: Session) -> None:
    """Birimler + demo kullanıcılar (idempotent)."""
    departments = DepartmentRepository(session)
    users = UserRepository(session)

    for code, name in DEPARTMENTS:
        if departments.get_by_code(code) is None:
            departments.add(Department(code=code, name=name))
    session.flush()

    by_code = departments.map_by_code()
    for demo in DEMO_USERS:
        if users.get_by_email(demo.email) is None:
            users.add(
                User(
                    full_name=demo.full_name,
                    email=demo.email,
                    password_hash=hash_password(demo.password),
                    role=demo.role,
                    department_id=by_code[demo.department_code].id if demo.department_code else None,
                )
            )
    session.commit()


def seed_demo_requests(session: Session, classifier: RequestClassifier) -> int:
    """Demo talepleri servis katmanı üzerinden oluşturur: takip kodu, ML yönlendirmesi ve
    log kayıtları gerçek akışla aynı şekilde üretilir."""
    requests = RequestRepository(session)
    if requests.has_any():
        return 0

    users = UserRepository(session)
    departments = DepartmentRepository(session)
    service = RequestService(
        session,
        requests,
        RequestLogRepository(session),
        ClassificationService(classifier, departments, get_settings().low_confidence_threshold),
    )
    admin = users.first_admin()
    if admin is None:
        raise RuntimeError("Önce seed_reference_data çalıştırılmalı.")

    now = utcnow()
    created = 0
    for item in DEMO_REQUESTS:
        citizen = users.get_by_email(item.citizen_email)
        if citizen is None:
            raise RuntimeError(f"Demo vatandaş bulunamadı: {item.citizen_email}")
        request = service.create(
            citizen,
            RequestCreate(
                title=item.title, description=item.description, district=item.district, neighborhood=item.neighborhood
            ),
        )
        staff = users.list_staff_by_department(request.department_id)
        actor = staff[0] if staff else admin
        for status, note in item.transitions:
            service.update_status(actor, request.id, status, note)

        # Gerçekçi bir zaman çizelgesi için tarihleri geriye kaydır.
        base = now - timedelta(days=item.days_ago, hours=(created * 5) % 11)
        detail = requests.get_by_id(request.id, with_logs=True)
        assert detail is not None
        detail.created_at = base
        last = base
        for index, log in enumerate(detail.logs):
            last = base + timedelta(hours=index * 6)
            log.created_at = last
        detail.updated_at = last
        session.commit()
        created += 1
    return created


def seed_all(session: Session, classifier: RequestClassifier) -> int:
    seed_reference_data(session)
    count = seed_demo_requests(session, classifier)
    logger.info("Seed tamamlandı: %d yeni talep.", count)
    return count

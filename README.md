# AkilliSehirTalep

[![CI](https://github.com/akifkeklik/akilli-sehir-talep/actions/workflows/ci.yml/badge.svg)](https://github.com/akifkeklik/akilli-sehir-talep/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688)

**Belediye Vatandaş Talep Yönetimi ve Akıllı Birim Yönlendirme Sistemi**

> Bu proje bağımsız bir eğitim / portföy çalışmasıdır. Herhangi bir resmî kurumla bağlantısı yoktur. Tüm kişiler, talepler ve eğitim verisi **sahtedir**.

---

## 1. Proje Özeti ve Çözdüğü Problem

Büyükşehir belediyelerine her gün yüzlerce talep gelir: su arızası, çöp, bozuk yol, gürültü, web sitesi hatası… Bu taleplerin **doğru birime elle dağıtılması** yavaştır. Can güvenliği riski taşıyan bir talep ("su borusu patladı", "ağaç devrildi") sıradan bir talebin arkasında bekleyebilir.

AkilliSehirTalep bu sorunu üç adımda çözer:

1. **Vatandaş** talebini serbest metinle yazar.
2. **Yerel ML modeli** talebi 6 birimden birine yönlendirir ve önceliğini (LOW → URGENT) belirler. Güvenlik kuralları kritik ifadelerde önceliği otomatik yükseltir.
3. **Birim personeli** yalnızca kendi biriminin taleplerini görür ve durumu günceller. Her değişiklik denetim kaydına (audit log) **atomik** olarak yazılır. Vatandaş, takip koduyla süreci izler.

Hiçbir ücretli veya harici API kullanılmaz. Model tamamen lokal çalışır.

| Birim kodu | Birim |
|---|---|
| `KOSKI` | Su ve Kanalizasyon Hizmetleri |
| `ULASIM` | Ulaşım Hizmetleri |
| `ZABITA` | Zabıta |
| `CEVRE` | Çevre Koruma ve Temizlik |
| `PARK_BAHCE` | Park ve Bahçeler |
| `BILGI_ISLEM` | Bilgi İşlem ve Akıllı Şehir |

## 2. Teknoloji Yığını

| Katman | Teknoloji |
|---|---|
| API | Python 3.12+, FastAPI, Pydantic v2 |
| Veri erişimi | SQLAlchemy 2.x ORM. Varsayılan SQLite, `.env` ile PostgreSQL |
| ML | scikit-learn (TF-IDF + LogisticRegression), joblib |
| Güvenlik | JWT access token + refresh token rotation, bcrypt, RBAC, CORS, CSP ve güvenlik başlıkları |
| Hız sınırı | Kayan pencere algoritması; tek sunucuda bellek, çoklu sunucuda Redis |
| Gözlemlenebilirlik | JSON loglar + request ID, Prometheus `/metrics` ve alarm kuralları, Grafana panosu, liveness/readiness uçları |
| Arayüz | HTML + CSS + Vanilla JS (ES modules), kütüphanesiz inline SVG grafikler |
| Migration | Alembic (sürümlü şema değişiklikleri) |
| Test | pytest + FastAPI TestClient (104 test) |
| Dağıtım | Dockerfile + docker-compose (API + PostgreSQL 16 + Redis 8; isteğe bağlı Prometheus 3 + Grafana 13) |

## 3. Mimari

### 3.1 Katmanlı mimari ve istek akışı

```mermaid
flowchart LR
    subgraph Client["İstemci"]
        V["Vatandaş ekranı<br/>/"]
        P["Personel paneli<br/>/panel"]
        S["Swagger<br/>/docs"]
    end

    subgraph API["FastAPI"]
        MW["Middleware<br/>CORS · Güvenlik başlıkları"]
        R["Routers<br/>auth · requests · ml · analytics"]
        D["Depends<br/>JWT doğrulama · RBAC · servis fabrikaları"]
        EH["Exception handlers<br/>standart JSON hata"]
    end

    subgraph Domain["İş katmanı"]
        SV["Services<br/>AuthService · RequestService<br/>ClassificationService · AnalyticsService"]
        ML["ML<br/>RequestClassifier<br/>TF-IDF + LogReg + kurallar"]
    end

    subgraph Data["Veri katmanı"]
        RP["Repositories<br/>User · Department · Request · RequestLog"]
        DB[("SQLite / PostgreSQL")]
    end

    V & P & S -->|HTTP + Bearer JWT| MW --> R
    R --> D --> SV
    SV --> ML
    SV --> RP --> DB
    R -. hata .-> EH
```

```
app/
├── api/
│   ├── deps.py            # DI: oturum, kullanıcı, rol kontrolü, servis fabrikaları
│   └── routers/           # İnce HTTP katmanı (iş kuralı içermez)
├── core/                  # config (.env), security (JWT, bcrypt), exceptions, middleware, rate_limit
├── db/                    # engine/session, Base, seed
├── models/                # SQLAlchemy ORM modelleri + enum ve durum makinesi
├── schemas/               # Pydantic giriş/çıkış şemaları
├── repositories/          # Sadece veri erişimi (sorgular)
├── services/              # İş kuralları, yetki kontrolleri, transaction sınırları
├── ml/                    # Eğitim verisi, sınıflandırıcı, model kayıt defteri
└── main.py                # Uygulama fabrikası
migrations/                # Alembic: env.py + versions/0001_initial_schema.py
frontend/                  # index.html (vatandaş), panel.html (personel), css/, js/
scripts/                   # train_model.py, seed.py
tests/                     # pytest
```

### 3.2 Talep oluşturma akışı

```mermaid
sequenceDiagram
    actor C as Vatandaş
    participant API as POST /api/v1/requests
    participant RS as RequestService
    participant CS as ClassificationService
    participant ML as RequestClassifier
    participant DB as Veritabanı

    C->>API: başlık, açıklama, ilçe, mahalle (+JWT)
    API->>API: JWT doğrula, rol = CITIZEN mi?
    API->>RS: create(citizen, data)
    RS->>CS: route(metin)
    CS->>ML: predict(metin)
    ML-->>CS: birim kodu, güven, öncelik, kural
    CS-->>RS: Department kaydı + karar
    RS->>DB: BEGIN
    RS->>DB: INSERT requests (benzersiz takip kodu)
    RS->>DB: INSERT request_logs (NULL → NEW)
    RS->>DB: COMMIT
    RS-->>C: 201 Created + takip kodu
```

### 3.3 ER diyagramı (3NF)

```mermaid
erDiagram
    DEPARTMENTS ||--o{ USERS : "personel bağlı"
    DEPARTMENTS ||--o{ REQUESTS : "yönlendirilir"
    USERS ||--o{ REQUESTS : "oluşturur"
    REQUESTS ||--o{ REQUEST_LOGS : "geçmişi"
    USERS ||--o{ REQUEST_LOGS : "değiştirir"

    DEPARTMENTS {
        int id PK
        string name UK
        string code UK
    }
    USERS {
        int id PK
        string full_name
        string email UK "index"
        string password_hash
        string role "CITIZEN | STAFF | ADMIN"
        int department_id FK "nullable"
        datetime created_at
    }
    REQUESTS {
        int id PK
        string tracking_code UK "index"
        int citizen_id FK
        int department_id FK
        string title
        text description
        string district
        string neighborhood
        string status "NEW | IN_PROGRESS | RESOLVED | REJECTED"
        string priority "LOW | MEDIUM | HIGH | URGENT"
        float predicted_confidence "0..1 CHECK"
        datetime created_at
        datetime updated_at
    }
    REQUEST_LOGS {
        int id PK
        int request_id FK
        int changed_by FK
        string old_status "nullable"
        string new_status
        text note
        datetime created_at
    }
```

### 3.4 Durum makinesi

```mermaid
stateDiagram-v2
    [*] --> NEW: Talep oluşturuldu
    NEW --> IN_PROGRESS
    NEW --> REJECTED: not zorunlu
    IN_PROGRESS --> RESOLVED
    IN_PROGRESS --> REJECTED: not zorunlu
    RESOLVED --> [*]
    REJECTED --> [*]
```

Geçersiz geçişler (ör. `NEW → RESOLVED`) `400 BUSINESS_RULE_VIOLATION` döner. İzin verilen sonraki durumlar API yanıtında `allowed_next_statuses` alanıyla gelir. Tek doğruluk kaynağı sunucudur.

## 4. Kurulum ve Çalıştırma

### 4.1 Yerel (SQLite)

```bash
# 1) Sanal ortam ve bağımlılıklar
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

# 2) Ortam değişkenleri
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # çıktıyı JWT_SECRET_KEY'e yazın

# 3) Modeli eğit (accuracy + karışıklık matrisi yazdırır)
python -m scripts.train_model

# 4) Migration'ları uygula (alembic upgrade head) ve demo veriyi yükle
python -m scripts.seed

# 5) Sunucuyu başlat
uvicorn app.main:app --reload
```

| Adres | İçerik |
|---|---|
| http://localhost:8000 | Vatandaş ekranı (talep oluşturma, canlı tahmin, takip) |
| http://localhost:8000/panel | Personel / yönetici paneli |
| http://localhost:8000/docs | Swagger UI (sağ üstteki **Authorize** ile token girin) |
| http://localhost:8000/health | Hazırlık kontrolü (veritabanı, model, hız sınırı deposu) |
| http://localhost:8000/metrics | Prometheus metrikleri |

> Model dosyası yoksa uygulama ilk açılışta modeli otomatik eğitir. `train_model` adımı yalnızca metrikleri görmek içindir.

### 4.2 Docker (PostgreSQL)

```bash
cp .env.example .env      # JWT_SECRET_KEY, POSTGRES_PASSWORD, METRICS_TOKEN, GRAFANA_ADMIN_PASSWORD doldurun
docker compose up --build                         # api + db + redis
docker compose --profile monitoring up --build    # ek olarak Prometheus + Grafana
```

Compose üç servis açar: `api`, `db` (PostgreSQL) ve `redis` (hız sınırı sayaçları). Docker'da loglar JSON formatındadır.

`--profile monitoring` ile iki servis daha açılır:

| Adres | Ne var |
|---|---|
| http://localhost:3000 | **Grafana panosu** (giriş yapmadan salt okunur açılır; düzenlemek için `admin` + `GRAFANA_ADMIN_PASSWORD`) |
| http://localhost:9090/alerts | Prometheus alarm kuralları ve durumları |

İki adres de yalnızca bu bilgisayardan erişilebilir (`127.0.0.1`'e bağlı).

Model imaj oluşturulurken eğitilir. Konteyner açılışında seed çalışır. Seed idempotenttir: tekrar açılışta veriyi çoğaltmaz.

### 4.3 PostgreSQL'e geçiş (Docker olmadan)

`.env` içinde tek satır değişir:

```
DATABASE_URL=postgresql+psycopg2://kullanici:sifre@localhost:5432/akillisehir
```

Kod değişikliği gerekmez. Tüm sorgular ORM üzerinden üretilir.

### 4.4 Veritabanı migration'ları (Alembic)

Uygulama açılışında ve `scripts.seed` içinde `alembic upgrade head` otomatik çalışır. Elle kullanım:

```bash
alembic current                                  # veritabanı hangi sürümde?
alembic revision --autogenerate -m "aciklama"    # modeli değiştirdikten sonra yeni migration üret
alembic upgrade head                             # en son sürüme yükselt
alembic downgrade -1                             # bir adım geri al
alembic upgrade head --sql                       # SQL'i çalıştırmadan göster (DBA incelemesi için)
```

Bağlantı adresi `alembic.ini` içinde tutulmaz; `.env` dosyasındaki `DATABASE_URL` kullanılır. `test_migrations.py`, migration'ların modellerle birebir aynı şemayı ürettiğini doğrular.

### 4.5 Testler

```bash
pytest -q
```

### 4.6 Demo hesaplar

> Yalnızca yerel demo içindir. Gerçek bir ortamda kullanılmamalıdır.

| Rol | E-posta | Parola | Birim |
|---|---|---|---|
| ADMIN | `admin@akillisehir.demo` | `Admin123!` | Tümü |
| STAFF | `koski.personel@akillisehir.demo` | `Personel123!` | KOSKI |
| STAFF | `ulasim.personel@akillisehir.demo` | `Personel123!` | ULASIM |
| CITIZEN | `vatandas1@akillisehir.demo` | `Vatandas123!` | — |
| CITIZEN | `vatandas2@akillisehir.demo` | `Vatandas123!` | — |

## 5. REST API

Tüm uç noktalar `/api/v1` altındadır (`/health`, `/health/live` ve `/metrics` hariç).

| Metot | Yol | Yetki | Açıklama |
|---|---|---|---|
| POST | `/auth/register` | Herkese açık | Vatandaş kaydı. Rol her zaman `CITIZEN` |
| POST | `/auth/login` | Herkese açık | 15 dakikalık access token + 7 günlük refresh token döner |
| POST | `/auth/refresh` | Refresh token | Yeni token çifti verir, eskisini iptal eder (rotation) |
| POST | `/auth/logout` | Refresh token | Oturum zincirini iptal eder (`204`) |
| GET | `/auth/me` | Giriş yapmış | Oturumdaki kullanıcı |
| GET | `/departments` | Herkese açık | Birim listesi |
| POST | `/requests` | CITIZEN | Talep oluşturur. ML birim ve öncelik tahmini yapar, takip kodu üretir |
| GET | `/requests` | Giriş yapmış | Rol bazlı kapsam. `status`, `priority`, `department_id`, `search`, `page`, `page_size` filtreleri |
| GET | `/requests/{id}` | Giriş yapmış | Detay, log geçmişi ve `allowed_next_statuses` |
| GET | `/requests/track/{tracking_code}` | Herkese açık | Kişisel veri içermeyen takip özeti |
| PATCH | `/requests/{id}/status` | STAFF (kendi birimi) / ADMIN | Durum günceller. Log kaydı aynı transaction'da yazılır |
| POST | `/ml/predict` | Giriş yapmış | Metinden birim, öncelik, güven skoru ve alternatifler |
| GET | `/analytics/summary` | STAFF / ADMIN | Birim, durum ve öncelik bazlı özet. Personel yalnızca kendi birimini görür |
| GET | `/health/live` | Herkese açık | Canlılık: süreç ayakta mı |
| GET | `/health` | Herkese açık | Hazırlık: veritabanı, model ve hız sınırı deposu |
| GET | `/metrics` | `METRICS_TOKEN` (tanımlıysa) | Prometheus formatında metrikler |

**Görünürlük kuralları**

| Rol | Listede gördükleri | Başkasının talebine erişim |
|---|---|---|
| CITIZEN | Yalnızca kendi talepleri | `404`. Talebin var olduğu bile sızdırılmaz (IDOR koruması) |
| STAFF | Yalnızca kendi biriminin talepleri | Başka birimin talebi için `403` |
| ADMIN | Tüm talepler | Tam yetki |

**Standart hata formatı**

```json
{
  "success": false,
  "status": 422,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Gönderilen veriler doğrulanamadı.",
    "details": [{"field": "title", "message": "String should have at least 5 characters", "type": "string_too_short"}]
  },
  "path": "/api/v1/requests"
}
```

| Kod | Ne zaman |
|---|---|
| 200 / 201 | Başarılı / oluşturuldu |
| 400 | İş kuralı ihlali (geçersiz durum geçişi, notsuz reddetme) |
| 401 | Token yok, geçersiz veya süresi dolmuş; hatalı giriş bilgisi |
| 403 | Rol veya birim yetkisi yok |
| 404 | Kayıt yok ya da vatandaşın görme yetkisi yok |
| 409 | Aynı e-posta ile kayıt |
| 429 | Hız sınırı aşıldı. `Retry-After` başlığı ne kadar bekleneceğini söyler |
| 422 | Doğrulama hatası (eksik/uzun alan, bilinmeyen alan, bozuk JSON) |
| 500 | Beklenmeyen hata. Ayrıntı yalnızca sunucu loguna yazılır |

**Örnek: tahmin**

```bash
curl -X POST localhost:8000/api/v1/ml/predict \
  -H "Authorization: Bearer <TOKEN>" -H "Content-Type: application/json" \
  -d '{"text": "Sokağımızda su borusu patladı, cadde su altında"}'
```

```json
{
  "department": {"id": 1, "name": "Su ve Kanalizasyon Hizmetleri", "code": "KOSKI"},
  "confidence": 0.9287, "low_confidence": false,
  "priority": "URGENT", "priority_confidence": 0.7707,
  "priority_source": "model", "matched_rule": null,
  "alternatives": [
    {"department": {"id": 1, "name": "Su ve Kanalizasyon Hizmetleri", "code": "KOSKI"}, "probability": 0.9287},
    {"department": {"id": 3, "name": "Zabıta", "code": "ZABITA"}, "probability": 0.021},
    {"department": {"id": 4, "name": "Çevre Koruma ve Temizlik", "code": "CEVRE"}, "probability": 0.0178}
  ]
}
```

## 6. Uygulanan Mühendislik Prensipleri

### Veritabanı: 3NF
- Her tablo tek bir varlığı temsil eder. Birim adı yalnızca `departments` tablosunda tutulur, talepler birime `department_id` ile bağlanır. Böylece güncelleme anomalisi oluşmaz.
- Tekrarlayan grup yoktur. Durum geçmişi ayrı bir tabloda (`request_logs`) satır satır tutulur.
- Kısıtlar: `UNIQUE` (email, tracking_code, birim adı/kodu), `FOREIGN KEY` (`ON DELETE RESTRICT/CASCADE`), `CHECK` (güven skoru 0..1).
- İndeksler: `email`, `tracking_code`, `status`, `priority`, `created_at`, ayrıca personel listesinin en sık sorgusu için birleşik `(department_id, status)`.

### ACID ve transaction
- Durum güncellemesi ve log kaydı **tek transaction** içindedir. Herhangi bir adım hata verirse `rollback` yapılır. Bu davranış testle kanıtlanmıştır: `test_status_update_is_atomic` log yazımını yapay olarak bozar ve talebin durumunun değişmediğini doğrular.
- PostgreSQL'de `SELECT ... FOR UPDATE` ile satır kilidi alınır. Aynı talebi aynı anda güncelleyen iki personel birbirinin değişikliğini ezemez.
- Talep oluşturma da atomiktir: talep ve ilk log birlikte yazılır.

### SOLID ve temiz mimari
- **S**: Router yalnızca HTTP ile ilgilenir, Service iş kuralını uygular, Repository yalnızca sorgu yazar, ML modülü veritabanını bilmez.
- **O**: Yeni bir öncelik kuralı eklemek için `PRIORITY_RULES` listesine bir satır eklemek yeterlidir; çekirdek kod değişmez.
- **L / I**: Şemalar giriş (`InputModel`) ve çıkış (`ORMModel`) olarak ayrılmıştır.
- **D**: Servisler bağımlılıklarını constructor ile alır. FastAPI `Depends` zinciri bunları kurar, testlerde `dependency_overrides` veya `monkeypatch` ile değiştirilebilir.

### Kimlik doğrulama ve yetkilendirme
- **JWT** (HS256): `sub`, `role`, `type`, `iat`, `exp` alanları taşınır. Algoritma listesi sabittir, `alg=none` saldırısı mümkün değildir. Süresi dolmuş veya imzası bozuk token `401` döner.
- **Refresh token rotation**: Access token 15 dakikada dolar. Refresh token rastgele ve opak bir değerdir (JWT değildir), veritabanında yalnızca SHA-256 özeti saklanır (`refresh_tokens` tablosu).
  - Her `/auth/refresh` çağrısında eski token iptal edilir, yenisi verilir.
  - İptal edilmiş bir token tekrar gelirse token çalınmış demektir: aynı girişten türeyen tüm zincir (`family_id`) iptal edilir, kullanıcı yeniden giriş yapar. Diğer cihazlardaki oturumlar etkilenmez.
  - `/auth/logout` zinciri sunucuda kapatır. Arayüz 401 aldığında sessizce yeniler ve isteği bir kez tekrarlar.
  - Demo arayüzü token'ları `sessionStorage`'da tutar. Gerçek bir sistemde refresh token `HttpOnly` + `Secure` + `SameSite=Strict` cookie'de tutulmalıdır; böylece JavaScript, dolayısıyla XSS, ona erişemez.
- **bcrypt** (cost 12): Parolalar tuzlanmış hash olarak saklanır. 72 bayt sınırı açıkça doğrulanır, sessizce kesilmez.
- **Zamanlama saldırısı önlemi**: Kayıtlı olmayan e-postada da hash karşılaştırması yapılır ve aynı hata mesajı döner. Böylece "bu e-posta kayıtlı mı?" sorusu yanıttan anlaşılamaz.
- **RBAC**: `require_roles(...)` dependency'si rol kontrolünü yapar. Birim kapsamı servis katmanında uygulanır ve istemci değiştiremez.
- **Mass-assignment koruması**: Giriş şemaları `extra="forbid"` kullanır. İstemci `role`, `status` veya `department_id` gönderirse istek `422` ile reddedilir.

### Girdi güvenliği
- **SQL Injection**: Ham SQL yoktur, tüm sorgular parametreli ORM ifadeleridir. `LIKE` aramasında `%` ve `_` karakterleri kaçışlanır. Testler giriş, arama ve takip kodu alanlarında enjeksiyon denemelerinin etkisiz kaldığını doğrular.
- **XSS**: Arayüz kullanıcı verisini **yalnızca `textContent`** ile basar; `innerHTML` hiç kullanılmaz. Sunucu sıkı bir **CSP** gönderir (`script-src 'self'`, satır içi script ve stil yok). Ayrıca `X-Content-Type-Options`, `X-Frame-Options: DENY` ve `Referrer-Policy` başlıkları eklenir.
- **Doğrulama**: Pydantic ile alan uzunlukları, enum değerleri, sayfa boyutu üst sınırı (100) ve takip kodu biçimi (regex) kontrol edilir.
- **Gizli bilgiler**: Tümü `.env` dosyasından okunur ve `.env` git'e eklenmez. Production ortamında `JWT_SECRET_KEY` boşsa veya 32 karakterden kısaysa uygulama açılmaz.
- **CORS**: Yalnızca `.env` içinde listelenen origin'lere izin verilir. Cookie kullanılmaz, token `Authorization` başlığında taşınır.
- **Rate limiting (kayan pencere)**: Her IP için son N saniyedeki istek zamanları tutulur ve limit aşılınca `429` + `Retry-After` döner. Algoritma `app/core/rate_limit.py` içindedir, hazır bir limiter kütüphanesi kullanılmadı.

  | Uç nokta | Varsayılan limit | Neden |
  |---|---|---|
  | `POST /auth/login` | 10 / dakika | Parola deneme (brute force) saldırısı |
  | `POST /auth/register` | 5 / saat | Sahte hesap yağmuru |
  | `GET /requests/track/{kod}` | 30 / dakika | Takip kodu tahmin etme (enumeration) |
  | `POST /ml/predict` | 60 / dakika | CPU harcayan uç noktanın kötüye kullanımı |
  | `POST /auth/refresh`, `/auth/logout` | 30 / dakika | Token deneme |

  **Sayaçlar nerede?** `REDIS_URL` boşsa süreç belleğinde. Tanımlıysa Redis'te, böylece tüm sunucular aynı sayacı paylaşır.
  - Redis tarafında her anahtar bir *sorted set*'tir. Sayma işi bir Lua betiğiyle Redis içinde **atomik** yapılır; iki sunucu aynı anda sayıp limiti aşamaz.
  - Zaman Redis'in kendi saatinden alınır, sunucu saatleri farklı olsa da sonuç değişmez.
  - Anahtarlar pencere süresi sonunda kendiliğinden silinir.
  - Redis'e ulaşılamazsa istekler engellenmez, o sunucu geçici olarak kendi belleğinde sayar (*fail-open + yedek*). Böylece Redis arızası sistemi durdurmaz, ama koruma da tamamen kalkmaz.

### Gözlemlenebilirlik (loglama ve izleme)
- **Request ID**: Her isteğe benzersiz bir kimlik verilir. Kimlik `X-Request-ID` yanıt başlığına, hata gövdesine (`request_id`) ve o isteğin tüm log satırlarına yazılır. Vatandaşın ilettiği tek bir kimlikle ilgili tüm loglar bulunur. Dışarıdan gelen kimlik yalnızca güvenli bir biçimdeyse kabul edilir (log enjeksiyonuna karşı).
- **Yapılandırılmış log**: `LOG_FORMAT=json` iken her satır tek bir JSON nesnesidir (`ts`, `level`, `logger`, `message`, `request_id` ve bağlam alanları). ELK, Loki gibi araçlar alanlara göre filtreleyebilir. Geliştirmede okunaklı metin formatı kullanılır.
- **Kişisel veri loglanmaz**: Talep başlığı, açıklaması ve adres loga yazılmaz; yalnızca takip kodu, birim ve öncelik yazılır (KVKK).
- **Prometheus `/metrics`**:

  | Metrik | Ne için |
  |---|---|
  | `http_requests_total{method,route,status}` | Trafik ve hata oranı (ör. 5xx yüzdesi) |
  | `http_request_duration_seconds` (histogram) | Yanıt süresi, p95/p99 gecikme |
  | `akillisehir_auth_events_total{event}` | Başarılı/başarısız giriş, refresh, token hırsızlığı tespiti |
  | `akillisehir_rate_limited_total{limiter}` | Saldırı belirtisi |
  | `akillisehir_citizen_requests_created_total{department,priority}` | Birim ve öncelik bazında iş yükü |

  - Etiketlerde gerçek URL değil route şablonu kullanılır (`/api/v1/requests/{request_id}`). Böylece her ID yeni bir zaman serisi açmaz (*cardinality explosion*).
  - `METRICS_TOKEN` tanımlıysa `/metrics` için `Authorization: Bearer <token>` gerekir.
- **Grafana panosu** (`monitoring/grafana/dashboards/akillisehir.json`): Pano kod olarak saklanır ve Grafana açılırken otomatik yüklenir (*dashboard as code*). Dört bölümden oluşur:

  | Bölüm | Paneller |
  |---|---|
  | Genel durum | API ayakta mı, istek/sn, 5xx hata oranı, p95 yanıt süresi, token hırsızlığı şüphesi |
  | Trafik ve performans | Uç nokta bazında trafik, durum kodları, p50/p95/p99 gecikme, en yavaş 5 uç nokta |
  | Güvenlik | Giriş/refresh/logout olayları, hız sınırına takılan istekler |
  | İş metrikleri | Birim bazında ve önceliğe göre yeni talepler |

- **Alarm kuralları** (`monitoring/prometheus/alerts.yml`): Prometheus bu kuralları 15 saniyede bir değerlendirir. Gerçek bir sistemde Alertmanager bunları e-posta veya Slack'e iletir.

  | Alarm | Ne zaman |
  |---|---|
  | `ApiDown` | API'ye 1 dakika ulaşılamazsa |
  | `HighErrorRate` | 5 dakika boyunca isteklerin %5'inden fazlası 5xx ise |
  | `SlowResponses` | p95 yanıt süresi 10 dakika boyunca 1 saniyeyi geçerse |
  | `BruteForceSuspected` | Dakikada 20'den fazla başarısız giriş olursa |
  | `RefreshTokenReuse` | Kullanılmış bir refresh token tekrar gelirse |
  | `RateLimitSpike` | Dakikada 30'dan fazla istek hız sınırına takılırsa |

  Prometheus `/metrics`'i token ile okur. Token yapılandırma dosyasında yer almaz, `.env`'den gelir.
- **Sağlık uçları**: `/health/live` yalnızca sürecin ayakta olduğunu söyler; başarısızsa orkestratör süreci yeniden başlatır. `/health` veritabanı ve modeli kontrol eder; başarısızsa (`503`) yük dengeleyici o sunucuya trafik göndermez.

### ML pipeline

```mermaid
flowchart LR
    T["Talep metni"] --> N["Türkçe normalizasyon<br/>I→ı, İ→i, noktalama"]
    N --> W["TF-IDF kelime 1-2 gram"]
    N --> C["TF-IDF karakter 3-5 gram"]
    W & C --> U["FeatureUnion"]
    U --> D["LogReg → Birim + güven"]
    U --> P["LogReg → Öncelik"]
    T --> K["Güvenlik kuralları<br/>patlama, yangın, yaralı…"]
    P & K --> M["max(model, kural)"]
```

- **Neden karakter n-gram?** Türkçe eklemeli bir dildir. "borusu", "borular" ve "borumuz" ortak parçalar üzerinden eşleşir, kök bulucu (stemmer) gerekmez.
- **Veri seti**: `app/ml/training_data.py` içinde 132 sentetik örnek var (6 birim × 22, dengeli). Bilerek kafa karıştırıcı örnekler eklendi (ör. "parktaki kablosuz internet" → BILGI_ISLEM).
- **Değerlendirme**: Küçük veri setinde tek bir train/test bölmesi yanıltıcı olabilir, bu yüzden **5 katlı stratified çapraz doğrulama** kullanılır.

| Metrik (5-kat CV) | Değer |
|---|---|
| Birim doğruluğu | **%72** (rastgele tahmin: %17) |
| Öncelik doğruluğu, yalnızca model | %36 (rastgele tahmin: %25) |
| Seed talepleri (eğitimde olmayan 18 cümle) | 18/18 doğru birim |

- **Dürüst sınırlama**: Öncelik modeli küçük veriyle zayıftır. Bu yüzden kritik ifadeler için **kural katmanı** eklendi. Kurallar önceliği yalnızca **yükseltir**, asla düşürmez. Güven skoru %40'ın altındaysa talep panelde "kontrol et" olarak işaretlenir (human-in-the-loop).
- **Model kalıcılığı**: joblib ile kaydedilir. scikit-learn sürümü değişmişse veya dosya bozuksa uygulama modeli otomatik yeniden eğitir.

## 7. Testler

`pytest -q` sonucu: **101 passed, 3 skipped**. Atlanan 3 test gerçek Redis ister (`TEST_REDIS_URL`); CI'da Redis servisiyle çalışır, orada **104 passed** olur.

| Dosya | Kapsam |
|---|---|
| `test_auth.py` | Kayıt, mükerrer e-posta (409), rol enjeksiyonu (422), zayıf parola, giriş, hatalı şifre (401), kullanıcı numaralandırma, sahte/süresi dolmuş token, 403 senaryoları |
| `test_requests.py` | Oluşturma ve otomatik yönlendirme, rol bazlı listeleme, filtre ve sayfalama, IDOR (404), başka birim (403), durum geçişleri ve log, geçersiz geçiş (400), **transaction rollback**, herkese açık takip, analitik |
| `test_ml.py` | "su borusu patladı" → KOSKI, "otobüs gecikti" → ULASIM ve diğer birimler, kural önceliği, Türkçe normalizasyon, CV doğruluk eşiği, kaydet/yükle, `/ml/predict` |
| `test_rate_limit.py` | Kayan pencere algoritması (sahte saat ile), login'de 429 + Retry-After, takip kodu sınırı, kapatma ayarı |
| `test_migrations.py` | `upgrade head` tüm tabloları kuruyor mu, migration'lar modellerle birebir aynı mı, `downgrade` çalışıyor mu |
| `test_refresh_tokens.py` | Rotation, eski token tekrar kullanılınca zincirin iptali, diğer cihazların etkilenmemesi, logout, süre dolumu, hash'li saklama, refresh token'ın access token yerine kullanılamaması |
| `test_redis_rate_limit.py` | Gerçek Redis'te limit ve Retry-After, **iki sunucunun aynı sayacı paylaşması**, anahtar süresi, Redis kapalıyken bellek yedeğine düşme |
| `test_observability.py` | Request ID üretimi ve doğrulaması, hata gövdesinde request ID, JSON log formatı, route şablonlu metrikler, giriş hatası sayacı, metrik token koruması, liveness/readiness |
| `test_security.py` | Login, arama ve takip kodunda SQL Injection denemeleri, LIKE kaçışlama, XSS payload, güvenlik başlıkları, 422 formatı, bilinmeyen alanlar, bozuk JSON, parola hash'i |

Testler geçici bir SQLite veritabanında çalışır, her test temiz tablolarla başlar ve gerçek veritabanına dokunulmaz.

**Sürekli entegrasyon (GitHub Actions):** Her push ve PR'da iki iş çalışır:
1. **Tests**: Python 3.12 ve 3.13 üzerinde, yanında gerçek bir Redis servisiyle model eğitimi ve `pytest`.
2. **Docker (PostgreSQL, Redis, Prometheus, Grafana)**: `docker compose --profile monitoring up` ile beş servis açılır. Ardından şunlar doğrulanır:
   - `/health`, giriş ve seed verisi (18 talep)
   - Refresh token rotation ve eski token'ın reddi
   - `/metrics`'in token istemesi
   - 11. hatalı girişte `429` ve sayaçların gerçekten Redis'te olması
   - Logların JSON formatında ve request ID içermesi
   - Prometheus yapılandırmasının ve 6 alarm kuralının geçerli olması
   - Prometheus'un API'yi token ile okuyabilmesi
   - Panodaki **her sorgunun** Prometheus'ta hatasız çalışması
   - Grafana'nın veri kaynağını ve 13 panelli panoyu yüklemesi, panonun giriş yapmadan salt okunur açılması

## 8. Bilinen Sınırlamalar ve Geliştirme Fikirleri

- Personelin yanlış yönlendirilen talebi başka birime aktarması (re-routing) ve bu düzeltmelerle modelin yeniden eğitilmesi
- Refresh token'ın `HttpOnly` cookie'ye taşınması (arayüz şu an `sessionStorage` kullanıyor)
- Alarmların Alertmanager ile e-posta veya Slack'e iletilmesi
- Çok worker'lı çalıştırmada Prometheus multiprocess modu
- Fotoğraf ekleme ve harita üzerinde konum seçimi
- Öncelik modeli için daha fazla etiketli veri

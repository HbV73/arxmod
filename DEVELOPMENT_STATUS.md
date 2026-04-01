# وضعیت توسعه و ادامهٔ مسیر (Route Planner Web)

این فایل برای **حفظ زمینه بین سشن‌ها** است: چه ساخته شده، چه تصمیم‌هایی گرفته شده، بعدی چیست.

**مرجع دسکتاپ (فقط خواندن spec / فایل `.db`):** پوشهٔ **`desktop9/`** در **ریشهٔ همین ریپو** (`routeplanner-web/desktop9/`). محصول برای توسعه **نسخهٔ وب** است؛ دسکتاپ منبع حقیقت دادهٔ legacy و رفتار ذخیره‌سازی SQLite است، **بدون import runtime** در API وب.

---

## تصمیم‌های معماری (ثابت نگه دارید)

- محصول نهایی **وب + MySQL**؛ دسکتاپ Tkinter **هدف توسعهٔ جدید نیست**.
- **`routeplanner-web`** شامل **`desktop9/`** به‌صورت vendored است؛ API وب از آن پوشه در زمان اجرا **import نمی‌کند** (اسکریپت‌های ETL مستقل‌اند).
- نام پوشهٔ هسته **`kernel/`** است (در طرح گاهی `platform` گفته شده بود) تا با ماژول استاندارد پایتون `platform` تداخل نداشته باشد.
- الگو: **هستهٔ نازک (`kernel`) + ماژول‌های دامنه (`modules/`)**؛ داده از طریق **SQLAlchemy + Alembic** روی MySQL.

---

## الان کجاییم؟ (پیاده‌سازی شده)

| بخش | مسیر / یادداشت |
|-----|----------------|
| وابستگی‌ها و بسته | `pyproject.toml` |
| MySQL / Docker API | `docker-compose.yml` (شبکهٔ خارجی `net`، بدون publish پورت)، نمونه env در `.env.example` |
| هسته HTTP | `kernel/app.py` — `create_app`, lifespan, `/health`، envelope خطا (`kernel/http/error_handlers.py`)، CORS کاملاً باز، ثبت خودکار `router` از `modules/*/router.py` (`kernel/http/router_registry.py`) |
| observability (پایه) | لاگ ساختاریافته JSON با `structlog` (`kernel/observability.py` + `LOG_LEVEL`)؛ ردگیری OTLP اختیاری وقتی `OTEL_EXPORTER_OTLP_ENDPOINT` set باشد (FastAPI + SQLAlchemy) |
| persistence | `kernel/persistence/` — engine، session factory، `get_db` در `kernel/http/deps.py` |
| middleware | `X-API-Version`, `X-Request-Id` در `kernel/http/middleware.py` |
| مدل مشتری | `modules/customers/infrastructure/models.py` — هم‌تراز `CustomerORM` در `desktop9/database/orm_models.py` |
| migration | `001` … `007` (هستهٔ دامنه)؛ **`008_auth_rbac_mysql`** — جداول JWT/RBAC (`auth_users`, نقش، مجوز، refresh token) |
| قرارداد JSON | همهٔ پاسخ‌ها: `status` (bool)، `message`، `data` (null / لیست / شیء)، `code` (عدد؛ معمولاً HTTP یا کدهای اپ بعدی) — `kernel/http/response.py` |
| API اسلایس customers | `GET /api/v1/customers` — لیست در `data` |
| API اسلایس visits | `GET /api/v1/visits` — همان قرارداد؛ query اختیاری `cn`, `from`, `to` (بازهٔ `visit_date`) |
| API اسلایس call-ins | `GET /api/v1/callins` — همان؛ هر آیتم شامل آرایهٔ `orders`؛ query اختیاری `cn`, `from`, `to` روی `call_date` |
| API فاز ۱ (KV / جداول فرعی) | `GET /api/v1/settings` و `/routes` (blob در `data`)، `operational-tasks`، `customer-metrics` (لیست در `data`) |
| مدل ویزیت | `modules/visits/...` — هم‌تراز `VisitORM` دسکتاپ |
| مدل call-in / سفارش | `modules/callins/...` — هم‌تراز `CallInORM` / `CallInOrderORM` |
| تنظیمات / مسیرها (blob) | `modules/settings` → `app_settings`؛ `modules/routing` → `routes_snapshot` (ردیف singleton `id=1`)؛ معادل ذخیرهٔ دسکتاپ: کلیدهای `kv` در `desktop9/database/storage.py` |
| operational_tasks / customer_metrics | `modules/operational_tasks`، `modules/customer_metrics` — هم‌تراز ORM در `desktop9/database/orm_models.py` |
| auth (وب) | `modules/auth/` — ورود، JWT، refresh، نقش/مجوز در DB؛ **جدا از** `rbac.py` داخل دسکتاپ (فقط مفهومی مشابه). CLI اولین ادمین: `scripts/bootstrap_admin.py`؛ `README.md` |
| ورود ASGI | `api_server/` — `uvicorn api_server:app` |
| ETL از SQLite | اسکریپت‌های تکی در `scripts/` + `etl_sqlite_all_to_mysql.py`؛ `recompute_customer_metrics_mysql.py` برای پر کردن متریک از جدول `visits` روی MySQL؛ خروجی `.db` مورد انتظار از **desktop9** |
| تست | `tests/` — نیاز به MySQL؛ بدون DB تست‌ها skip می‌شوند |
| CI | `.github/workflows/ci.yml` |
| راه اجرا | `README.md` |

---

## مرز وب در برابر schema کامل desktop9

| محدوده | توضیح |
|--------|--------|
| **روی MySQL / مدل‌های وب** | جداول هم‌تراز `orm_models.py`: customers, visits, callins, callin_orders, operational_tasks, customer_metrics؛ به‌علاوه snapshotهای `settings`/`routes` و جداول **auth** وب. |
| **فقط در SQLite دسکتاپ (فعلاً روی وب نیست)** | migrationهای اضافی `desktop9/database/migrations/` (مثلاً plan_snapshots، day_routes، cacheهای مسیر، tier history، و غیره). تا وقتی فیچری به آن‌ها نیاز ندارد، نیازی به تکرار روی MySQL نیست. |

---

## نقشهٔ فازها (بک‌اند)

| فاز | هدف | وضعیت |
|-----|-----|--------|
| ۰ | هسته + customers / visits / callins (read + ETL) | انجام |
| ۱ | تکمیل دادهٔ خام legacy در MySQL (settings، routes، operational_tasks، customer_metrics + ETL / recompute) | انجام |
| ۱b | پایهٔ auth وب (JWT + RBAC در DB + migration `008`) | انجام |
| ۲ | API نوشتن (POST/PATCH) برای جریان حداقلی | بعدی |
| ۳ | Planning به‌صورت سرویس / worker | بعدی |
| ۴ | محافظت سراسری routeها، rate limiting، FULLTEXT؛ observability پیشرفته / متریک | بعدی (پایهٔ لاگ + OTEL و ماژول auth هست) |
| ۵ | فرانت + راهنمای مهاجرت کاربر | بعدی |

---

## چه چیزهایی عمداً هنوز نیست (یا ناقص است)

- **فاز ۲:** نوشتن از API (`POST`/`PATCH`/…) برای visits، callins، customers در غلاف امن.
- **فاز ۳:** سرویس planning و ادغام با `routes_snapshot`.
- **فاز ۴:** اجباری کردن auth روی endpointها، rate limiting، **FULLTEXT**، متریک‌های عمیق‌تر.
- **فرانت‌اند** محصول وب (خارج از scope همین بک‌اند).
- **۱:۱ همهٔ جداول فرعی desktop9** (migrationهای ۰۰۱–۰۲۰ و غیره) مگر برای فیچر مشخص.

---

## بعد از این چه کار کنیم؟ (پیشنهاد ترتیب)

1. **فاز ۲:** `POST`/`PATCH` برای visits (و در صورت نیاز callins / customers)؛ سپس `PUT` برای settings/routes پشت auth.
2. **فاز ۳:** پورت تدریجی planning و ذخیرهٔ خروجی در `routes_snapshot`.
3. **فاز ۴–۵:** سخت‌گیری auth، جستجو، UI.
4. **پایان مهاجرت:** راهنمای `.db` از **desktop9** → `etl_sqlite_all_to_mysql.py` → وب؛ آرشیو/سبک‌سازی مرجع قدیمی در صورت دیگر استفاده‌نشدن.

---

## لینک‌های مرجع در `desktop9/` (فقط برای خواندن spec)

پیشوند همهٔ مسیرها: `desktop9/` در ریشهٔ ریپو.

| موضوع | فایل / نماد |
|--------|-------------|
| ستون‌های جداول اصلی | `database/orm_models.py` — `CustomerORM`, `VisitORM`, `CallInORM`, `CallInOrderORM`, `OperationalTaskORM`, `CustomerMetricsORM` |
| ذخیرهٔ SQLite، `kv`، بارگذاری/ذخیرهٔ ردیف‌ها | `database/storage.py`؛ bulk call-ins: `database/repository.py` (`replace_callins`, …) |
| شکل نرمال‌شده برای API/لیست‌ها | `services/api_data.py` — `get_customers`, `get_visits`, `get_callins`, `get_settings`, `get_routes` |
| API اختیاری دسکتاپ (FastAPI بدون UI) | `api.py` (بسیاری از نام‌ها mirror `api_data` است) |
| تکامل schema اضافی (روی وب تکرار نشده) | `database/migrations/*.py` |

---

## تاریخچهٔ کوتاه (برای یادآوری)

- اسلایس **M1 (customers + ETL + هسته FastAPI)** در `routeplanner-web` پیاده شد؛ بقیهٔ محصول در فازهای بعدی است.
- اسلایس **M2 (visits + ETL + GET فیلترپذیر)** اضافه شد (هم‌تراز `VisitORM` / KV در desktop9).
- اسلایس **M3 (callins + callin_orders + ETL + GET با orders توکار)** اضافه شد.
- **فاز ۱:** settings/routes snapshot، operational_tasks، customer_metrics + ETL زنجیره‌ای + recompute متریک از visits.
- **فاز ۱b:** ماژول **auth** + migration `008` + bootstrap CLI.

اگر این فایل را به‌روز کردید، **تاریخ و یک خط خلاصهٔ تغییر** در انتهای همین بخش اضافه کنید.

---

_آخرین به‌روزرسانی محتوا: 2026-03-31 — مرجع spec از desktop3 به desktop9؛ مرز schema؛ هم‌خوانی با auth و migration 008._

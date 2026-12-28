# ArxMod 0.3.0

[راهنمای فارسی Arx CLI و مثال کامل ساخت ماژول](docs/CLI.md)

از ریشهٔ سورس ابتدا `uv sync --locked --extra dev` و سپس `source .venv/bin/activate` را اجرا کنید. برای پیش‌نمایش، `arx make:module contacts --crud --dry-run` را بزنید. اعتبارسنجی با `arx module:validate` و بررسی تنظیمات با `arx doctor` انجام می‌شود.


هستهٔ ماژولار FastAPI برای شروع یک برنامهٔ جدید. پوشهٔ modules در تحویل اولیه هیچ ماژول تجاری ندارد. این نسخه جایگزین مستقیم پایگاه داده یا ماژول‌های نسخهٔ ۰٫۱ نیست. از دیتابیس خالی و حساب اختصاصی استفاده کنید. داده‌های قبلی دست‌نخورده می‌مانند و مهاجرت خودکار داده انجام نمی‌شود.

## شروع با PostgreSQL محلی

با Docker Compose دارای پشتیبانی از service_completed_successfully، از ریشهٔ پروژه اجرا کنید. فایل compose.postgres.yml فقط برای اجرای محلی با PostgreSQL داخلی است و DATABASE_URL را خودش تعیین می‌کند. رمز را برای اجرای بعدی همان volume نگه دارید.

```bash
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f compose.postgres.yml up --build
```

سپس http://127.0.0.1:8000/docs را باز کنید. اجرای کانتینر مهاجرت با خروج موفق پایان می‌یابد. سرویس API بعد از آن اجرا می‌شود.

## اتصال به دیتابیس دلخواه

با Python 3.11 یا جدیدتر و uv در ریشهٔ سورس کار کنید. ابتدا پایگاه مقصد و دسترسی را آماده کنید.

```bash
cp .env.example .env
# Set DATABASE_URL in .env
uv sync --locked --extra dev
source .venv/bin/activate
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

با pip نیز می‌توان در محیط مجازی از `python -m pip install -e '.[dev]'` استفاده کرد. برای اجرای تکرارپذیر فایل uv.lock را مبنا قرار دهید. با Docker و سرویس دیتابیس خارجی کافی است .env را تنظیم و `docker compose up --build` را اجرا کنید. در کانتینر، localhost به خود کانتینر اشاره می‌کند. از نام میزبان قابل دسترس در شبکه کانتینر استفاده کنید.

| موتور | نمونهٔ DATABASE_URL | آماده‌سازی |
|---|---|---|
| PostgreSQL پیش‌فرض | `postgresql://user:password@db:5432/arxmod` | Alembic با psycopg |
| MySQL | `mysql://user:password@db:3306/arxmod` | Alembic با asyncmy |
| MongoDB | `mongodb://user:password@db:27017/arxmod?authSource=admin` | مجموعه در اولین نوشتن ساخته می‌شود |
| Redis | `redis://:password@db:6379/0` | کلیدهای دارای پیشوند arxmod |

فقط یک URL فعال بگذارید. کاراکترهای خاص نام کاربری و رمز را percent-encode کنید. تنظیمات محیط بر فایل .env مقدم‌اند. در production تعیین صریح DATABASE_URL اجباری است. TLS و دسترسی‌های محدود هر سرویس را در مقصد و اتصال تنظیم کنید. برای Redis در صورت نیاز از rediss و برای MongoDB از mongodb+srv استفاده کنید. مقادیر واقعی اتصال را commit نکنید.

با تغییر URL، فرمان kernel.migrate را اجرا و برنامه را دوباره راه‌اندازی کنید. اجرای migration در استقرار چند replica یک مرحلهٔ جداگانه است. در MongoDB و Redis این فرمان از SQL عبور می‌کند. Alembic مستقیم فقط برای SQL است. جدول arxmod_records فقط زیرساخت ذخیرهٔ عمومی است. نسخهٔ 0001_storage از مدل جاری برنامه import نمی‌کند. قبل از اجرای migration جدید، SQL آن را بازبینی کنید. حذف جدول‌های خارج از metadata در autogenerate فیلتر شده است.

## قرارداد قابل‌انتقال

در مسیر HTTP با Depends(get_store) قرارداد Store را بگیرید. در لایهٔ application فقط Store از kernel.persistence.ports را وارد کنید. در lifecycle ماژول از app.state.store استفاده کنید.

```python
from kernel.persistence.ports import Store


async def round_trip(store: Store) -> str | None:
    await store.put("demo:1", "سلام")
    return await store.get("demo:1")
```

- کلید حساس به بزرگی حروف و شامل ۱ تا ۱۶۰ کاراکتر از A-Z، a-z، ارقام، نقطه، دونقطه، خط تیره و زیرخط است.
- مقدار متن UTF-8 بدون NUL تا ۶۰۰۰۰ بایت است. برای JSON، تبدیل به متن و نسخه‌بندی سند بر عهدهٔ ماژول است.
- put تک‌کلیدی مقدار قبلی را جایگزین می‌کند. get برای کلید ناموجود None و delete برای حذف موفق True برمی‌گرداند. عملیات چندکلیدی، جست‌وجو، TTL و انتقال داده بین موتورهای متفاوت بخشی از این قرارداد نیستند.
- در Redis پایداری، eviction، حافظه و پشتیبان‌گیری را جداگانه تنظیم کنید. برای داده‌های ماندگار بدون بررسی این تنظیمات روی Redis حساب نکنید.
- برای قابلیت‌های بومی، adapter ماژول را در مرز زیرساخت به app.state.backend متصل کنید. SQL.transaction یک AsyncSession با commit در موفقیت و rollback در خطا می‌دهد. همهٔ repositoryهای یک عملیات باید از همان session استفاده کنند. متدهای Store مستقل‌اند و در این تراکنش شرکت نمی‌کنند. Mongo.client و RedisStore.client دسترسی بومی می‌دهند. استفاده از ORM، aggregation یا command اختصاصی برای جابه‌جایی موتور نیازمند adapter متناظر است.

## افزودن ماژول

در modules/example یک __init__.py خالی و یک module.py با محتوای زیر بسازید. این مثال آموزشی در سورس نصب نشده است.

```python
from fastapi import APIRouter
from kernel.modules.registry import Module
from kernel.http.response import ApiResponse

router = APIRouter(prefix="/example")


@router.get("/ping")
async def ping() -> ApiResponse[str]:
    return ApiResponse[str](data="pong")


module = Module(name="example", router=router, public=True)
```

مسیر /api/v1/example/ping ثبت می‌شود. از router تخت با مسیرهای HTTP استفاده کنید. نام descriptor باید با پوشه یکی باشد. وابستگی‌ها با dependencies به صورت tuple ثبت می‌شوند. ترتیب راه‌اندازی بر اساس وابستگی و ترتیب خروج معکوس آن است. lifespan تابع asynccontextmanager با ورودی app است. load_models یک تابع همگام بدون ورودی برای وارد کردن مدل‌های Alembic است. فعال‌سازی پیش‌فرض همهٔ ماژول‌هاست. برای انتخاب زیرمجموعه مثلاً ENABLED_MODULES=["example"] و برای غیرفعال کردن همه [] بگذارید. وابستگی‌های ماژول فعال هم باید در فهرست باشند. این انتخاب مانع اجرای revisionهای قبلی Alembic نمی‌شود.

مسیرهای ماژول به‌صورت پیش‌فرض خصوصی هستند. تنها برای router کاملاً عمومی public=True بگذارید. بدون ارائه‌دهنده هویت، مسیر خصوصی 401 می‌دهد. افزونهٔ هویت در lifespan خود app.state.authenticate را به تابع async با ورودی Request و خروجی Principal یا None متصل می‌کند. برای مجوز مشخص از Depends(require_permission("example.read")) استفاده کنید. مجوز سراسری ضمنی وجود ندارد. این هسته شامل ورود، صدور توکن، مدیریت کاربر و سیاست دسترسی سازمانی نیست.

## اجرا و کنترل کیفیت

- /live برای حیات پردازش است. /ready و /health اتصال به موتور انتخابی و در SQL وجود جدول پایه را بررسی می‌کنند. هنگام خرابی 503 برمی‌گردانند. این بررسی تضمین مجوز نوشتن نیست.
- CORS به شکل پیش‌فرض بسته است. CORS_ORIGINS آرایهٔ JSON از originهای دقیق است. DB_POOL_SIZE ظرفیت هر پردازش و DB_TIMEOUT بر حسب ثانیه است. برای tracing اختیاری، extra با نام telemetry و متغیر OTEL_EXPORTER_OTLP_ENDPOINT را تنظیم کنید.
- تست‌های پیش‌فرض دیتابیس زنده لازم ندارند. تست یکپارچه فقط روی سرویس دورریختنی محلی با نام arxmod_test یا شمارهٔ ۱۵ Redis اجرا می‌شود. نام تست به تنهایی تضمین جداسازی نیست. حساب و سرور را هم جدا نگه دارید. تست SQL روی پایگاه تست migration اجرا می‌کند. نمونه‌های چهار موتور در .github/workflows/ci.yml هستند.

```bash
ruff check .
ruff format --check .
mypy kernel modules api_server arx_cli
pytest -q
TEST_DATABASE_URL=postgresql://localhost:5432/arxmod_test pytest -q integration
```

آزمون‌های معماری importهای مستقیم را بررسی می‌کنند. در ماژول‌های دامنه، قراردادهای ارتباطی را در public.py نگه دارید. درگاه و DTO را در application، پیاده‌سازی ORM را در infrastructure و تبدیل خطا به پاسخ را در http قرار دهید. برای نوشتن هم‌زمان چند موجودیت از یک مرز تراکنش استفاده کنید.

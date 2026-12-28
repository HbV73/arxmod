# تست، CI و رفع خطا

[English](../TESTING.md) · [صفحه اصلی](../../README.md)

```bash
uv sync --locked --extra dev --extra telemetry
source .venv/bin/activate
arx module:validate
arx doctor
ruff check .
ruff format --check .
mypy kernel modules api_server arx_cli
pytest -q
```

| مجموعه | حوزه بررسی |
| --- | --- |
| tests/test_kernel.py | تنظیمات، انتخاب Adapter، Lifecycle و Cleanup، هدر، پاسخ تایپ‌دار، امنیت، Validation و Health |
| tests/test_architecture.py | استقلال Kernel، کشف ماژول و import لایه‌ها |
| tests/test_cli.py | init، نام و Schema نامعتبر، Dry Run، جلوگیری از بازنویسی و symlink، قالب، اجزا، گراف و خطاهای Validator و Doctor |
| modules/NAME/tests/ | تست Service و API تولیدی |
| integration/test_backends.py | /ready و عملیات Store روی موتور واقعی، فارسی، حساسیت حروف، هم‌زمانی و Rollback SQL |

Pytest به شکل پیش‌فرض tests و modules را با asyncio_mode auto جمع‌آوری می‌کند. تست تولیدی از Mock و FastAPI جدا استفاده می‌کند و امنیت کل Runtime و DB واقعی را نمی‌سنجد. برای تست کامل از create_app(settings, extensions=..., factory=...) و TestClient استفاده کنید. Fixture مستقل و کلید منحصر داشته باشید. تست منفی اعتبارسنجی، رکورد ناموجود، Retry، رد مجوز/مالکیت و Concurrency را اضافه کنید.

## تست واقعی چهار دیتابیس

سرویس و حساب موقت جدا ایجاد کنید. Fixture فقط localhost یا 127.0.0.1، نام arxmod_test برای SQL/Mongo و /15 برای redis و URL بدون query/fragment را قبول می‌کند. TEST_DATABASE_URL اجباری است. برای SQL دو بار upgrade و سپس alembic check اجرا می‌شود. نام محلی به تنهایی ضمانت جداسازی نیست. از حساب و سرویس مستقل استفاده کنید.

```bash
TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:5432/arxmod_test pytest -q integration
TEST_DATABASE_URL=mysql://arxmod:test@127.0.0.1:3306/arxmod_test pytest -q integration
TEST_DATABASE_URL=mongodb://127.0.0.1:27017/arxmod_test pytest -q integration
TEST_DATABASE_URL=redis://127.0.0.1:6379/15 pytest -q integration
```

مقادیر نمونه با سرویس‌های CI سازگارند و در محیط شخصی باید تنظیم شوند. تست Integration تغییر داده آزمایشی و Migration انجام می‌دهد؛ روی محیط عملیاتی اجرا نشود. این مجموعه قرارداد Store را می‌سنجد. تست بومی CRUD ماژول و قابلیت اختصاصی را اضافه کنید.

## CI

.github/workflows/ci.yml روی push و pull_request اجرا می‌شود. Ubuntu و Python 3.12 و سرویس‌های PostgreSQL 16، MySQL 8.0، Mongo 7 و Redis 7 دارد. وابستگی قفل‌شده نصب و Ruff، Mypy، Validator، Doctor و Pytest پیش‌فرض و چهار Integration جدا اجرا می‌شوند. دسترسی محتوا read-only است و انتشار یا استقرار ندارد.

## رفع خطا

| نشانه | راهکار |
| --- | --- |
| arx: command not found | uv sync --locked --extra dev و فعال‌سازی .venv یا uv run --locked arx |
| Run from an ArxMod source root | به مسیر ریشه حاوی pyproject.toml و kernel/modules/registry.py بروید |
| Existing file / symlink | نام جدید یا بازبینی تغییرات Git؛ بازنویسی اجباری وجود ندارد |
| Missing dependency / cycle | tuple وابستگی و ENABLED_MODULES را اصلاح و validate کنید |
| requires sql/mongo/redis | URL و ماژول فعال سازگار انتخاب کنید |
| /ready برابر 503 ولی docs باز است | host، حساب، DB، TLS، Timeout و جدول پایه SQL را بررسی کنید |
| 401 | Provider هویت نصب نشده یا اعتبارنامه معتبر نیست |
| 403 | مجوز دقیق در Principal وجود ندارد |
| 422 | فیلدهای اجباری، نوع، کلید و حجم JSON را بررسی کنید |
| Multiple heads | تاریخچه revision را بازبینی و ادغام کنید |
| NotImplementedError Migration | دو تابع Migration خام را تکمیل کنید |
| اتصال pytest ناموفق | سرویس محلی موقت و TEST_DATABASE_URL معتبر |
| Git Patch ناموفق | نسخه و diff را بررسی کنید؛ Patch را به اجبار اعمال نکنید |

در تحویل اولیه ۰٫۳، ۴۵ تست پیش‌فرض موفق و Mypy و Ruff بدون خطا بودند. تست جداگانه CRUD تولیدی روی چهار موتور واقعی نیز انجام شده بود. این شواهد مربوط به محیط آزمون قبلی است و ضمانت CI فعلی یا Production نیست. پس از تغییر مجدداً بررسی‌ها را اجرا کنید.

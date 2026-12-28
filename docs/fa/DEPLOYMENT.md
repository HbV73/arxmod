# استقرار و Observability

این راهنما حالت پیش‌فرض را توضیح می‌دهد. برای تغییر رفتار احراز هویت، دسترسی به داده و اجرای کارها [امکانات اختیاری](EXTENSIONS.md) را ببینید.

[English](../DEPLOYMENT.md) · [صفحه اصلی](../../README.md)

## توسعه محلی

دیتابیس جدا را آماده و DATABASE_URL را در .env تعیین کنید.

```bash
uv sync --locked --extra dev
source .venv/bin/activate
arx doctor
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

python -m api_server هم Uvicorn را روی 0.0.0.0:8000 بدون Reload اجرا می‌کند؛ دسترسی را محدود کنید. در ترمینال دوم:

```bash
curl -i http://127.0.0.1:8000/live
curl -i http://127.0.0.1:8000/ready
```

live پاسخ 200 با ApiResponse[None] دارد. ready در موفقیت 200 و data.db=ok، در شکست 503، status=false، message=Unavailable و data.db=error می‌دهد. SQL جدول پایه arxmod_records را بدون خواندن رکورد Probe می‌کند، Mongo و Redis سرویس را Ping می‌کنند. Ready ضمانت دسترسی نوشتن یا وجود همه جدول‌ها نیست.

## Docker Compose

PostgreSQL محلی همراه API:

```bash
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f compose.postgres.yml up --build
docker compose -f compose.postgres.yml ps -a
```

سرویس postgres:16 و volume pgdata و Healthcheck ساخته می‌شوند. migrate پس از سلامت DB اجرا و API پس از خروج موفق آن بالا می‌آید. URL از db:5432 استفاده می‌کند. رمز را برای اجراهای بعدی همان Volume حفظ کنید.

دیتابیس بیرونی PostgreSQL/MySQL/Mongo/Redis:

```bash
# ابتدا DATABASE_URL و تنظیمات لازم را در .env تعیین کنید.
docker compose up --build
docker compose ps -a
```

docker-compose.yml از .env برای migrate و api استفاده می‌کند و DB خارجی را ایجاد نمی‌کند. سرویس بیرونی باید از شبکه کانتینر قابل دستیابی باشد. localhost کانتینر با localhost میزبان فرق دارد. هر دو تنظیم Compose پورت 8000 را روی 127.0.0.1 میزبان Bind می‌کنند. migrate سرویس یک‌بار اجراست و پایان موفق آن طبیعی است. Dockerfile از Python 3.12-slim، uv 0.13.15، وابستگی frozen، نصب non-editable و کاربر app استفاده می‌کند. مستندات کامل و تست‌ها و extraهای dev و telemetry در Image پیش‌فرض نصب نمی‌شوند؛ توسعه ابزار و تست را در سورس انجام دهید.

## لاگ و Trace

Structlog خروجی JSON با Timestamp UTC ISO و سطح لاگ را در stdout می‌دهد. Middleware شناسه درخواست را به contextvars متصل می‌کند. Exception Handler نوع خطا را بدون نمایش ورودی ثبت می‌کند. با X-Request-Id لاگ‌ها را مرتبط کنید و Log Redaction، Metrics و Access Log را در استقرار تنظیم کنید.

```bash
uv sync --locked --extra telemetry
source .venv/bin/activate
export OTEL_SERVICE_NAME=arxmod-api
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

مقصد باید OTLP HTTP Receiver موجود و مجاز باشد. در صورت غیرخالی بودن endpoint، TracerProvider سراسری با Batch Exporter و Instrumentation FastAPI فعال می‌شود. SQL Instrumentation و Metrics Exporter صریح در این نسخه تنظیم نشده‌اند. متغیرهای OTEL از محیط پردازش خوانده می‌شوند و جزو Settings نیستند. Image پیش‌فرض extra مربوط را ندارد؛ برای فعال کردن در کانتینر Build را تطبیق دهید. محتویات Span و Lifecycle Exporter را پیش از Production بازبینی کنید.

## چک‌لیست Production

- Build از Commit تاییدشده و Lock File، همراه Test Gate در Staging.
- URL صریح Production، CORS محدود، Identity Provider، Policy دسترسی و Tenant و Secret خارج از Git.
- پشتیبان‌گیری و تایید Schema. Migration بازبینی‌شده یک بار جدا از Startup Worker اجرا شود. برای NoSQL فرایند نسخه‌بندی داده طراحی شود.
- Replica پس از Migration موفق اجرا شود. مسیر /ready برای دریافت ترافیک و /live برای حیات پردازش. تعداد Worker را با سقف Pool هر پردازش و CPU/Memory تنظیم کنید.
- TLS، Rate Limit، Audit، Backup، Alert و محدودیت دسترسی مسیر عملیاتی در زیرساخت.
- Rollback برنامه با نسخه سازگار و آزمایش‌شده. بازگشت Schema مستقل است و احتمال حذف داده دارد. Reverse migration خودکار انجام نمی‌شود.
- بررسی در میزبان مقصد. در تحویل صرفاً مستندات، اجرای Docker و CI میزبانی‌شده تایید نشده است.

مرجع Dockerfile، compose.postgres.yml، docker-compose.yml، api_server/__main__.py، kernel/app.py و kernel/observability.py است.

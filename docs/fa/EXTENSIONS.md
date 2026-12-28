# امکانات اختیاری ۰٫۵

[English](../EXTENSIONS.md) · [خانه](../../README.md)

همه امکانات داخلی در شروع خاموش‌اند. تنظیمات را در .env بگذارید و برنامه و پردازشگر را با هم دوباره اجرا کنید. دستور پایین در یک ترمینال خصوصی به ترتیب توکن تصادفی، اثر انگشت و زمان پایان اعتبار یک‌ساعته را چاپ می‌کند. توکن را امن نگه دارید و فقط دو مقدار آخر را جایگزین کنید.

```bash
python -c 'import secrets,hashlib,time; t=secrets.token_urlsafe(32); print(t,hashlib.sha256(t.encode()).hexdigest(),int(time.time())+3600)'
```

```dotenv
FEATURES=["auth","rbac","tenancy","events","jobs","scheduler"]
AUTH_TOKENS={"REPLACE_DIGEST":{"subject":"service","tenant":"org1","roles":["writer"],"expires_at":REPLACE_UNIX_SECONDS}}
ROLE_PERMISSIONS={"writer":["records.write"]}
QUEUE_PATH=arx-jobs.sqlite3
```

توکن تصادفی با ۳۲ تا ۵۱۲ نویسه ASCII را با هدر Authorization: Bearer TOKEN روی HTTPS بفرستید. برای ابطال، اثر انگشت را حذف و سرویس را دوباره اجرا کنید. این راهکار برای هویت ثابت سرویس‌هاست. برای ورود کاربران [حساب‌ها](SERVICES.md) را ببینید. امکانات tenancy و rbac به auth یا accounts نیاز دارند. برای محدود کردن عملیات نوشتن، Depends(require_permission("records.write")) را به مسیر مربوط اضافه کنید. مولد CRUD خودش مجوز هر عملیات را تعیین نمی‌کند.

## جداسازی سازمان‌ها

هر توکن متعلق به یک سازمان است. هدر ارسالی کاربر سازمان را تغییر نمی‌دهد. همه مسیرهای ماژول حتی مسیر عمومی در این حالت احراز هویت می‌خواهند. سلامت و مستندات API مستقل‌اند. در module.py مقدار storage را store یا none قرار دهید. برای افزونه نصب‌شده Module.storage را تعیین کنید. اتصال مستقیم یا نوع نامشخص مانع شروع برنامه می‌شود. از app.state.store استفاده کنید. کلیدها برای هر سازمان جدا محاسبه می‌شوند. داده‌های قبلی خودکار منتقل نمی‌شوند. ابتدا نسخه پشتیبان بگیرید، مالک هر رکورد را مشخص و داده‌ها را منتقل کنید. اجرای هم‌زمان دو حالت روی یک صف یا دیتابیس خطرناک است. جداسازی در سطح برنامه و روی دیتابیس مشترک انجام می‌شود. کد سفارشی یا اتصال مستقیم کنترل جداگانه می‌خواهد.

## رویداد و صف

نمونه زیر را به‌عنوان lifespan ماژول با Module(lifespan=setup, ...) ثبت کنید. ماژول‌های برنامه و پردازشگر یکسان باشند.

```python
from contextlib import asynccontextmanager


@asynccontextmanager
async def setup(app):
    async def refresh(payload):
        await app.state.store.put("summary", payload["value"])

    async def queue_refresh(payload):
        await app.state.jobs.enqueue("reports.refresh", payload, delay=1)

    app.state.jobs.register("reports.refresh", refresh)
    app.state.events.subscribe("reports.changed", queue_refresh)
    app.state.jobs.every("org1-summary", "reports.refresh", 3600, {"value": "daily"}, scope="org1")
    yield
```

در مسیر ماژول دستور `await request.app.state.events.publish("reports.changed", {"value": "updated"})` را اجرا کنید. گیرنده‌ها به‌ترتیب در همان فرایند اجرا می‌شوند. خطا به فراخواننده برمی‌گردد و ادامه ارسال را متوقف می‌کند. رویداد ذخیره یا بین سرورها منتشر نمی‌شود. صف، داده JSON و سازمان را نگه می‌دارد. مجوز کار حساس را هنگام اجرا دوباره بررسی کنید. تکرار کار نباید نتیجه اشتباه بسازد.

در لینوکس `python -m kernel.worker` را جدا اجرا کنید. فایل خصوصی SQLite نسخه ۳٫۳۵ به بالا باید روی دیسک محلی مشترک همان سرور باشد. مهلت اجرای کار ۶۰ ثانیه و مهلت بازیابی پس از قطع پردازشگر ۹۰ ثانیه است. کار باید لغوپذیر باشد. خطاهای معمول پس از ۲ و ۴ ثانیه مجدد امتحان می‌شوند. بعد از سه تلاش ردیف‌های failed=1 در جدول jobs را بررسی کنید. کار موفق حذف می‌شود. زمان‌بندی به jobs نیاز دارد. اولین اجرا در اولین بررسی صف است و پس از آن با فاصله ثابت تکرار می‌شود. نوبت‌های ازدست‌رفته جمع نمی‌شوند. کلید مستقل برای هر سازمان انتخاب کنید. در حالت تک‌سازمانی scope را حذف کنید.

## افزونه مستقل

در pyproject.toml بسته مورد اعتماد، نمونه Module با نام analytics را مانند زیر معرفی کنید. با `uv add /path/to/analytics` نصب و فایل قفل را ثبت کنید. در .env مقدار `ENABLED_EXTENSIONS=["analytics"]` را بگذارید. بسته باید هنگام ساخت تصویر در دسترس باشد. افزونه می‌تواند به ماژول داخلی و افزونه فعال دیگر وابسته باشد. وابستگی‌های ماژول داخلی را داخلی نگه دارید. فایل‌های تغییر ساختار دیتابیس را در پروژه میزبان ثبت کنید. پیش از استقرار `arx doctor` را اجرا کنید.

```toml
[project.entry-points."arxmod.extensions"]
analytics = "analytics.plugin:module"
```

## استقرار روی یک سرور

در .env خصوصی، DATABASE_URL را به دیتابیس قابل دسترس تنظیم کنید. HTTPS و محدودیت دسترسی به مستندات API را در پراکسی اعمال کنید. از دیتابیس و فضای صف پشتیبان بگیرید. برای حالت دارای صف `docker compose -f compose.production.yml --profile jobs up -d --build` را اجرا کنید و بدون صف گزینه --profile jobs را حذف کنید. وضعیت سرویس‌ها را با `docker compose -f compose.production.yml --profile jobs ps` و مسیر /ready کنترل کنید. خطاهای پردازشگر و صف جداگانه بررسی شوند. بازیابی و بازگشت نسخه را ابتدا در محیط آزمایشی تمرین کنید. پیش از تغییر تنظیمات صف پردازشگر را متوقف کنید و فضای صف را هنگام ارتقا حذف نکنید.

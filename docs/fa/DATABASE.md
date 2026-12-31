# تنظیمات، دیتابیس و Migration

[مدیریت هسته و تغییرات دیتابیس](CORE.md) · مسیرهای kernel در پروژه‌های جدید داخل بستهٔ نصب‌شده‌اند. برای اجرای هر دو تاریخچهٔ SQL از `arx migrate` استفاده کن.

این راهنما حالت پیش‌فرض را توضیح می‌دهد. برای تغییر رفتار احراز هویت، دسترسی به داده و اجرای کارها [امکانات اختیاری](EXTENSIONS.md) را ببینید.

[English](../DATABASE.md) · [صفحه اصلی](../../README.md)

Settings از .env و متغیر محیط می‌خواند (متغیر محیط اولویت دارد). کلید ناشناخته نادیده گرفته می‌شود. هر نمونه برنامه یک Backend دارد و تغییر URL داده‌های قبلی را منتقل نمی‌کند.

| تنظیم | پیش‌فرض | مقادیر |
| --- | --- | --- |
| ENVIRONMENT | development | development، testing، production |
| DATABASE_URL | postgresql://localhost:5432/arxmod | schemeهای جدول؛ host اجباری؛ نام DB جز Redis اجباری |
| DB_TIMEOUT | 5 | ۱ تا ۱۲۰ ثانیه |
| DB_POOL_SIZE | 10 | عدد صحیح ۱ تا ۵۰۰ |
| CORS_ORIGINS | [] | آرایه JSON از Origin دقیق HTTP(S)، بدون مسیر و wildcard و credential و query |
| LOG_LEVEL | INFO | DEBUG، INFO، WARNING، ERROR |
| ENABLED_MODULES | تعیین نشده / None | آرایه JSON نام ماژول؛ [] همه را غیرفعال می‌کند |
| API_VERSION_HEADER | v1 | فقط v1 |

در Production باید DATABASE_URL صریح تعیین شود. SecretStr در نمایش متعارف تنظیمات URL را ماسک می‌کند. رمز، TLS و دسترسی واقعی را تنظیم کنید و کاراکترهای خاص رمز را percent-encode کنید. .env اصلی را Commit نکنید.

| موتور | نمونه DATABASE_URL | Driver |
| --- | --- | --- |
| PostgreSQL | `postgresql://user:password@localhost:5432/arxmod` | Psycopg 3 Async |
| MySQL | `mysql://user:password@localhost:3306/arxmod` | Asyncmy |
| MongoDB | `mongodb://user:password@localhost:27017/arxmod?authSource=admin` | PyMongo Async |
| Redis | `redis://:password@localhost:6379/0` | Redis Async |

schemeهای postgresql+psycopg، mysql+asyncmy، mongodb+srv و rediss نیز پذیرفته می‌شوند. در Docker از DNS درست استفاده کنید؛ localhost خود کانتینر است. پس از آماده‌سازی سرویس و دسترسی، URL را تغییر دهید و Migration لازم و راه‌اندازی مجدد را انجام دهید.

## قرارداد Store

```python
from kernel.persistence.ports import Store


async def round_trip(store: Store) -> str | None:
    await store.put("demo:1", "سلام")
    return await store.get("demo:1")
```

PortableStore از app.state.store یا Dependency get_store قابل دریافت است. کلید ASCII مطابق [a-zA-Z0-9._:-] با طول ۱ تا ۱۶۰ و مقدار UTF-8 تا ۶۰۰۰۰ بایت بدون NUL پذیرفته می‌شود. رشته خالی معتبر است. put در سطح کلید جایگزین اتمیک انجام می‌دهد؛ get برای عدم وجود None و delete نتیجه bool دارد. جست‌وجو، TTL، تراکنش چندکلیدی و CAS قرارداد عمومی ندارند.

| حالت | ساختار فیزیکی |
| --- | --- |
| Store روی SQL | arxmod_records با record_key و payload TEXT |
| Store روی Mongo | arxmod_records با _id و payload |
| Store روی Redis | arxmod:KEY |
| ماژول store | پیشوند NAME:KEY |
| ماژول sql | جدول mod_NAME با id رشته‌ای ۹۶ و payload TEXT |
| ماژول mongo | مجموعه mod_NAME با _id و متن JSON |
| ماژول redis | arxmod:mod:NAME:KEY |

Adapter اختصاصی باید با Backend سازگار باشد. SQL و Mongo/Redis اختصاصی ناسازگار در یک نمونه نمی‌توانند هم‌زمان فعال باشند. فقط ماژول‌های سازگار و وابستگی‌هایشان را فعال کنید. Join، Aggregation و Query اختصاصی به Adapter اختصاصی نیاز دارند.

## تراکنش و اتصال بومی

SQL با pre-ping، recycle ۱۸۰۰ ثانیه، pool_size، max_overflow صفر، pool/connect timeout و عدم نمایش پارامتر SQL ساخته می‌شود. SQL.sessions() برای خواندن و SQL.transaction() برای تراکنش استفاده می‌شوند. خروج عادی Commit و استثنا Rollback دارد.

```python
from sqlalchemy import insert

from kernel.persistence.sql import SQL, records


async def insert_pair(db: SQL) -> None:
    async with db.transaction() as session:
        await session.execute(insert(records).values(record_key="pair:1", payload="one"))
        await session.execute(insert(records).values(record_key="pair:2", payload="two"))
```

برای عملیات چندمرحله‌ای همه Repositoryها از Session واحد استفاده کنند. متدهای Store و Repository تولیدی تراکنش خود را دارند و خودکار به Session بیرونی ملحق نمی‌شوند. برای این سناریو Repository را با Session واحد تزریق کنید. MySQL می‌تواند DDL را جداگانه Commit کند؛ Rollback کاربردی ضمانت بازگردانی Schema نیست. جدول‌های پیش‌فرض MySQL از utf8mb4 و utf8mb4_bin استفاده می‌کنند.

Mongo دارای timeout انتخاب سرور و عملیات، سقف pool و الزام acknowledged write است. Redis timeout اتصال و خواندن و سقف اتصال را تنظیم می‌کند. Mongo.client و RedisStore.client دسترسی بومی‌اند و در Lifespan بسته می‌شوند. Redis در Adapter فعلی TTL ندارد؛ پایداری، eviction، ظرفیت و Backup را جداگانه طراحی کنید.

## Migration

نسخه ۰٫۳ با 0001_storage آغاز می‌شود. دیتابیس نسخه ۰٫۱ Route Planner سازگار نیست و به مسیر انتقال جداگانه نیاز دارد.

```bash
alembic heads
alembic history
alembic upgrade head --sql
# SQL را بازبینی و مقصد توسعه یا staging را تایید کنید.
python -m kernel.migrate
alembic current
```

kernel.migrate برای SQL به head ارتقا می‌دهد و برای Mongo/Redis پیام عدم نیاز به SQL Migration می‌دهد. Alembic مستقیم فقط SQL را می‌پذیرد. اجرای offline از dialect و اجرای online از اتصال Async و run_sync استفاده می‌کند. ساخت ماژول sql یک revision ثابت اولیه و Hook load_models تولید می‌کند. شناسه تصادفی است و تولید هم‌زمان ممکن است چند head ایجاد کند.

برای تغییر سفارشی مدل را در load_models وارد و دستور زیر را اجرا کنید.

```bash
alembic revision --autogenerate -m "add contact index"
```

یا arx make:migration contacts و تکمیل دو جهت را انجام دهید. قبل از اعمال، SQL را بررسی و در DB موقت تست کنید. از وارد کردن ORM جاری داخل Migration قدیمی خودداری کنید. Autogenerate آنلاین جدول خارج از Metadata را نادیده می‌گیرد ولی سایر تغییرات مخرب ممکن است پیشنهاد شوند. ENABLED_MODULES فقط Metadata را انتخاب می‌کند و مانع اجرای revision موجود نمی‌شود. تغییر شکل داده Mongo/Redis و انتقال میان موتور‌ها نیاز به اسکریپت و تست محصول دارد.

مرجع کد kernel/config.py، kernel/persistence، kernel/migrate.py و alembic/env.py است.

## ورود به MySQL 8

برای خطای ۲۰۶۱ در شبکه آزمایشی ایزوله، متغیر MYSQL_SERVER_PUBLIC_KEY را برابر محتوای کلید عمومی معتبر RSA سرور با قالب PEM و سطرهای آغاز و پایان قرار دهید. برای کانتینر آزمایشی خودتان پیش از اجرای Migration و برنامه، NAME را در دستور `export MYSQL_SERVER_PUBLIC_KEY="$(docker exec NAME cat /var/lib/mysql/public_key.pem)"` جایگزین کنید. پس از تعویض کلید سرور مقدار را به‌روز کنید. این روش فقط برای تبادل رمز است. برای ترافیک عملیاتی از TLS با اعتبارسنجی گواهی استفاده کنید.

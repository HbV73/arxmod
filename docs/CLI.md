# راهنمای Arx CLI در نسخهٔ ۰٫۳

این ابزار از ریشهٔ پروژه اجرا می‌شود. کد اجراشوندهٔ ماژول‌های تولیدی هیچ وابستگی به CLI ندارد. برای نصب از Python 3.11 یا جدیدتر استفاده کنید. دستورهای این راهنما برای Bash هستند.

## شروع و کنترل سلامت

```bash
uv sync --locked --extra dev
source .venv/bin/activate
arx --help
arx module:list
arx module:validate
arx doctor
```

در پروژهٔ خالی خروجی فهرست خالی طبیعی است. اگر arx پیدا نشد، پس از sync از `uv run --locked arx --help` استفاده کنید. در نصب با pip، تغییر entry point نیازمند اجرای دوبارهٔ `python -m pip install -e '.[dev]'` است.

## ساخت اولین ماژول

در یک شاخهٔ آزمایشی، دستورهای زیر یک ماژول خصوصی با DTO تایپ‌دار و چهار عملیات HTTP می‌سازند. مثال‌ها جزو هسته نصب نشده‌اند.

```bash
printf '%s\n' '{"full_name":"str","active":"bool","score":"int"}' > /tmp/contacts-fields.json
arx make:module contacts --type domain --storage store --schema /tmp/contacts-fields.json --dry-run
arx make:module contacts --type domain --storage store --schema /tmp/contacts-fields.json
arx module:validate contacts
arx doctor
pytest -q modules/contacts
```

نام ماژول باید snake_case انگلیسی با حرف کوچک، حداکثر ۴۰ کاراکتر و غیر از کلمات رزروشدهٔ Python باشد. مسیر، فاصله، دو زیرخط پیاپی یا آغاز با عدد پذیرفته نمی‌شود. در صورت وجود مقصد یا symlink، تولید متوقف می‌شود. dry-run مسیرها را بدون نوشتن نمایش می‌دهد. در صورت خطای معمول نوشتن یا قالب‌بندی، فایل‌های تازهٔ همان عملیات جمع می‌شوند. هنگام تولید هم‌زمان در یک مخزن، ویرایش روی یک مقصد یا ایجاد هم‌زمان دو migration را انجام ندهید.

| گزینه | رفتار |
|---|---|
| --type simple | پیش‌فرض، DTO و سرویس سبک |
| --type domain | مدل Record در domain، استثنای دامنه و DTO مبتنی بر موجودیت |
| --type integration | قرارداد Gateway و ClientAdapter با تابع انتقال تزریقی. اتصال واقعی سرویس خارجی را خود پروژه تعیین می‌کند |
| --crud | تولید مسیرهای ایجاد، خواندن، جایگزینی و حذف. بدون این گزینه فقط GET در /ping ماژول تولید می‌شود |
| --schema FILE | فایل JSON تخت با map نام به str، int، float یا bool. همهٔ فیلدها اجباری‌اند. CRUD را فعال می‌کند. این قالب استاندارد کامل JSON Schema نیست |
| --public | تمام مسیرهای این router را عمومی می‌کند. در حالت معمول خاموش است |
| --depends NAME | نام یک ماژول موجود، قابل تکرار. وابستگی باید در تنظیمات فعال باشد |
| --with-tests و --with-docs | هر دو پیش‌فرض فعال‌اند. برای غیرفعال‌سازی از --no-with-tests و --no-with-docs استفاده کنید |
| --dry-run | پیش‌نمایش تمام دستورهای تولید |

در نبود schema فیلد value از نوع str ساخته می‌شود. کلید رکورد حداکثر ۹۶ کاراکتر انگلیسی، عدد، نقطه، زیرخط یا خط تیره است. حجم JSON ذخیره‌شده حداکثر ۶۰۰۰۰ بایت UTF-8 است.

### دسترسی و تست HTTP

پیش‌فرض private است. بدون provider معتبر، پاسخ 401 طبیعی است. برای یک نمونهٔ عمومی موقت فقط روی محیط محلی، نام تازه‌ای انتخاب کنید و از --public استفاده کنید. برای برنامهٔ واقعی بررسی دسترسی سطح عملیات و مالکیت رکورد را اضافه کنید. برچسب private فقط احراز هویت را الزامی می‌کند.

```bash
arx make:module sandbox_demo --crud --public
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

با دیتابیس توسعهٔ خالی و آماده، در ترمینال دوم اجرا کنید.

```bash
url=http://127.0.0.1:8000/api/v1/sandbox_demo
curl -i -X POST "$url" -H 'Content-Type: application/json' -d '{"value":"hello"}'
curl -i -X PUT "$url/item_1" -H 'Content-Type: application/json' -d '{"value":"سلام"}'
curl -i "$url/item_1"
curl -i -X DELETE "$url/item_1"
```

POST یک UUID جدید و پاسخ 201 می‌دهد. PUT روی کلید مشخص upsert می‌کند. خواندن یا حذف کلید ناموجود پاسخ 404 دارد. عملیات فهرست، جست‌وجو، فیلتر و pagination در این قرارداد تک‌کلیدی تعریف نشده‌اند. تست سرویس با Repository ساختگی و تست HTTP با router مجزا اجرا می‌شود. احراز هویت را روی برنامهٔ کامل بررسی کنید.

## انتخاب Persistence

| حالت | مقصد | نکته |
|---|---|---|
| store | رابط مشترک هسته با پیشوند ماژول | پیش‌فرض و قابل جابه‌جایی بین هر چهار موتور |
| sql | جدول mod_NAME با شناسه و متن JSON | SQLAlchemy، PostgreSQL یا MySQL. revision اولیه در alembic/versions تولید می‌شود |
| mongo | مجموعهٔ mod_NAME با _id و payload | MongoDB. محتوای payload رشتهٔ JSON است |
| redis | کلید arxmod:mod:NAME:KEY | Redis. TTL خودکار ندارد |
| none | بدون دیتابیس ماژول | با crud و schema ناسازگار است. خود هسته همچنان تنظیمات اتصال دارد |

هر نمونهٔ برنامه یک DATABASE_URL دارد. ماژول‌های اختصاصی ناسازگار را هم‌زمان فعال نکنید. برای نمونه اگر ماژول‌های contacts از نوع store و conversations از نوع mongo دارید، با MongoDB می‌توانید ENABLED_MODULES=["contacts","conversations"] بگذارید. تغییر موتور داده‌های قبلی را منتقل نمی‌کند. برای store و sql روی دیتابیس SQL پس از بازبینی revisionها از `python -m kernel.migrate` استفاده کنید. تولید ماژول هیچ migration را اجرا نمی‌کند. انتخاب ماژول فعال مانع اجرای revisionهای Alembic نمی‌شود.

## مدیریت پروژه و وابستگی‌ها

```bash
arx init ../my_product
arx make:module billing --type domain --storage sql
arx make:module stripe --type integration --storage none --depends billing
arx module:graph
arx module:graph --format json
arx module:list
arx module:validate
```

init از ریشهٔ سورس، هسته، ابزارها، فایل قفل، مستندات، CI، تست‌های پایه و اولین migration را در مسیر جدید ایجاد می‌کند. فایل .env، تاریخچهٔ Git، ماژول‌های تجاری و revisionهای بعدی کپی نمی‌شوند. تغییرات محلی فایل‌های هسته و CI در پروژهٔ جدید هم حضور خواهند داشت. پوشهٔ مقصد باید تازه باشد. سپس در آن پروژه sync کنید.

در نمودار Mermaid جهت فلش از مصرف‌کننده به وابستگی است. در JSON مقدار هر کلید آرایهٔ وابستگی‌های آن است. در module.py از انتساب مستقیم module = Module(...) با نام و tuple وابستگی صریح استفاده کنید. برای ارتباط بین ماژول‌ها فقط از public.py و با اعلام وابستگی استفاده کنید.

## ایجاد اجزای تکمیلی

```bash
arx make:controller contacts SearchController
arx make:service contacts SearchService
arx make:repository contacts SearchRepository
arx make:model contacts ContactRow
arx make:usecase contacts CreateContact
arx make:event contacts ContactCreated
arx make:test contacts SearchContract
arx make:migration contacts --dry-run
```

نام دوم PascalCase اختیاری است. فرمان‌ها فایل مستقل می‌سازند. controller، service، usecase و repository تکمیلی اسکلت متد دارند. رفتار و اتصال آن‌ها به مسیرها بر عهدهٔ توسعه‌دهنده است. event یک dataclass است و ارسال پیام ندارد. model مدل SQLAlchemy است و باید در load_models وارد شود. make:migration یک revision خام در ادامهٔ head ایجاد می‌کند. پیش از اجرا هر دو تابع upgrade و downgrade را پیاده کنید، در غیر این صورت اجرای آن عمداً متوقف خواهد شد. این دستور با migration اولیهٔ خودکار --storage sql تفاوت دارد.

## اعتبارسنجی در CI و رفع خطا

```bash
arx module:validate
arx doctor
ruff check .
ruff format --check .
mypy kernel modules api_server arx_cli
pytest -q
```

اعتبارسنج AST بدون import کردن کد ماژول، نام و ساختار، وابستگی مفقود و حلقوی، مسیرهای تکراری صریح، importهای مطلق و نسبی، فایل‌های ضروری و وجود نام متدهای async قرارداد Repository را بررسی می‌کند. نبود جفت تست در قالب تولیدی هشدار است. بررسی امضاهای کامل، رفتار زمان اجرا و importهای پویا به تست و type checker نیاز دارند. برای تداخل میان چند ماژول اعتبارسنج را بدون نام اجرا کنید.

doctor علاوه بر اعتبارسنجی، سازگاری موتور انتخابی با ماژول‌های فعال و ساخت OpenAPI را بررسی می‌کند. چون کد پروژه را import می‌کند، آن را در مخزن قابل اعتماد اجرا کنید. این فرمان اتصال یا lifespan را تست نمی‌کند. برای اتصال از /ready استفاده کنید. خروج موفق کد صفر، خطای بررسی کد ۱ و گزینهٔ نامعتبر کد ۲ دارد.

اگر فایل از قبل وجود دارد، نام تازه انتخاب کنید و تغییرات Git را بررسی کنید. اگر چند head در Alembic دارید، ابتدا تاریخچه را بررسی و ادغام کنید. برای اجرای تست دیتابیس واقعی، از راهنمای TEST_DATABASE_URL در README استفاده کنید.

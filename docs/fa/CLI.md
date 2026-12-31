# راهنمای کامل Arx CLI 0.6.0

[مدیریت هسته و تغییرات دیتابیس](CORE.md) · مسیرهای kernel در پروژه‌های جدید داخل بستهٔ نصب‌شده‌اند. برای اجرای هر دو تاریخچهٔ SQL از `arx migrate` استفاده کن.

`arx core:version` · `arx core:check [--version X.Y.Z]` · `arx core:upgrade --version X.Y.Z [--dry-run]` · `arx core:rollback [--dry-run]`

[update:check · self-update [--version X.Y.Z] · uninstall [--yes]](START.md)

[نصب مستقل، ساخت پروژه و دستورهای مدیریت](START.md)

[English](../CLI.md) · [صفحه اصلی](../../README.md)

## نصب و اجرا

```bash
uv sync --locked --extra dev
source .venv/bin/activate
arx --help
```

بدون فعال‌سازی محیط مجازی نیز می‌توانید از `uv run --locked arx --help` استفاده کنید. فرمان‌های ساخت ماژول را در ریشهٔ محصول دارای arx.toml یا ریشهٔ سورس فریم‌ورک اجرا کن. تمام زیر‌دستورها گزینه -h یا --help دارند. نقطه ورود در pyproject.toml به arx_cli.main:main متصل است.

## مرجع تمام دستورها

| دستور | ورودی موقعیتی | گزینه‌ها (به‌جز help) | خروجی |
| --- | --- | --- | --- |
| `arx init ../product` | مسیر مقصد اجباری | `--dry-run` | پروژه تازه از هسته فعلی |
| `arx make:module contacts` | نام ماژول | جدول بعد | ماژول و در SQL یک revision اولیه |
| `arx make:controller contacts SearchController` | ماژول، نام کلاس اختیاری | `--dry-run` | اسکلت Controller در http |
| `arx make:service contacts SearchService` | ماژول، نام اختیاری | `--dry-run` | اسکلت Service در application |
| `arx make:repository contacts SearchRepository` | ماژول، نام اختیاری | `--dry-run` | Protocol و Adapter اولیه |
| `arx make:model contacts ContactRow` | ماژول، نام اختیاری | `--dry-run` | مدل SQLAlchemy با ID رشته‌ای ۹۶ کاراکتر |
| `arx make:usecase contacts CreateContact` | ماژول، نام اختیاری | `--dry-run` | اسکلت Use Case در application |
| `arx make:migration contacts` | نام ماژول موجود | `--dry-run` | Revision خام بعد از head |
| `arx make:event contacts ContactCreated` | ماژول، نام اختیاری | `--dry-run` | dataclass ثابت با id رشته‌ای در domain |
| `arx make:test contacts SearchContract` | ماژول، نام اختیاری | `--dry-run` | تست نام manifest |
| `arx module:list` | ندارد | ندارد | فهرست مرتب ماژول‌ها |
| `arx module:validate contacts` | نام ماژول اختیاری | ندارد | کنترل استاتیک معماری |
| `arx module:graph` | ندارد | `--format mermaid\|json` پیش‌فرض mermaid | گراف وابستگی‌ها |
| `arx doctor` | ندارد | ندارد | کنترل ساختار، سازگاری موتور و OpenAPI |

دستورهای Component به ماژول موجود نیاز دارند. اگر نام دوم را ندهید، نام ماژول به PascalCase تبدیل و نوع جزء به انتهای آن اضافه می‌شود (مثل ContactsService). نام صریح مطابق `[A-Z][A-Za-z0-9]{0,62}` است. نام‌های True، None، False، Base، Protocol، Adapter، String و Mapped رد می‌شوند. نام فایل از تبدیل حروف بزرگ به زیرخط و حرف کوچک به دست می‌آید. Service، Controller، Use Case و Repository تکمیلی اسکلت قابل تکمیل‌اند. Event صرفاً داده است و پیام ارسال نمی‌کند. مدل SQL را در load_models وارد کنید. Migration خام تا تکمیل upgrade و downgrade عمداً خطا می‌دهد. اجزای تکمیلی خودکار به Router وصل نمی‌شوند.

## پارامترهای make:module

| پارامتر | مقدار و پیش‌فرض | عملکرد |
| --- | --- | --- |
| name | نام اجباری snake_case | ساخت پوشه زیر modules |
| `--type` | simple (پیش‌فرض)، domain، integration | انتخاب قالب |
| `--storage` | store (پیش‌فرض)، none، sql، mongo، redis | انتخاب ذخیره‌سازی |
| `--with-tests` / `--no-with-tests` | فعال | ایجاد یا حذف از برنامه تولید جفت تست |
| `--with-docs` / `--no-with-docs` | فعال | ایجاد یا عدم ایجاد README ماژول |
| `--public` | غیرفعال | عمومی کردن تمام مسیرهای Router |
| `--crud` | غیرفعال | ایجاد POST، GET تک‌رکورد، PUT، DELETE |
| `--schema JSON_FILE` | تعیین نشده | خواندن فیلدهای تخت و فعال کردن CRUD |
| `--depends DEPENDS` | خالی، قابل تکرار | نام ماژول وابسته موجود |
| `--dry-run` | غیرفعال | بررسی و نمایش مسیر فایل بدون نوشتن |

نام ماژول و فیلدها باید مطابق `[a-z][a-z0-9]*(?:_[a-z0-9]+)*`، حداکثر ۴۰ کاراکتر و خارج از کلمات رزروشده Python باشند. برای فیلد، نام‌های BaseModel و پیشوند model_ نیز ممنوع‌اند. مقصد موجود، symlink و وابستگی تکراری یا ناموجود باعث توقف می‌شود. در Dry Run تاریخچه Migration و فایل Schema ممکن است خوانده شوند. شناسه تصادفی Revision SQL می‌تواند در اجرای واقعی متفاوت باشد. گزینه بازنویسی اجباری وجود ندارد.

### قالب‌ها

- simple شامل DTO، Service و HTTP است.
- domain فایل‌های domain/entities.py برای Record مبتنی بر Pydantic و domain/exceptions.py برای DomainError را اضافه می‌کند.
- integration قرارداد Gateway و ClientAdapter با تابع انتقال async تزریقی را اضافه می‌کند. Ping اولیه به سرویس بیرونی متصل نمی‌شود.

در حالت‌های ذخیره‌سازی غیر از none، Port، Adapter، Controller و فایل تزریق وابستگی تولید می‌شوند. SQL مدل و Migration اولیه نیز دارد. در none سرویس تنها تابع همگام ping با خروجی pong است.

## مثال تولید از Schema

```bash
cat >/tmp/arx-contacts-fields.json <<'JSON'
{"full_name":"str","active":"bool","score":"int","balance":"float"}
JSON
arx make:module contacts --type domain --storage store --schema /tmp/arx-contacts-fields.json --dry-run
arx make:module contacts --type domain --storage store --schema /tmp/arx-contacts-fields.json
pytest -q modules/contacts
```

فرمت یک JSON تخت غیرخالی با نوع دقیق str، int، float یا bool است. این قالب، استاندارد کامل JSON Schema نیست. فیلدها اجباری‌اند، فیلد اضافی و اعداد اعشاری نامتناهی رد می‌شوند. بدون Schema یک فیلد value از نوع str وجود دارد. CRUD یا Schema با none رد می‌شود. بدون CRUD فقط GET /api/v1/NAME/ping ساخته می‌شود.

POST شناسه UUID hex می‌سازد و 201 همراه data.key و data.record می‌دهد. GET رکورد را می‌خواند، PUT آن را ایجاد یا جایگزین می‌کند و DELETE در صورت موفقیت true می‌دهد. GET و DELETE ناموجود 404 دارند. کلید مطابق `[a-zA-Z0-9._-]{1,96}` و سقف داده سریال‌شده ۶۰۰۰۰ بایت UTF-8 است. لیست، جست‌وجو، PATCH، صفحه‌بندی، قواعد یکتایی و جداسازی Tenant تولید نمی‌شوند.

## ساخت پروژه و گراف وابستگی

```bash
arx init ../my_product --dry-run
arx init ../my_product
cd ../my_product
uv sync --locked --extra dev
source .venv/bin/activate
arx make:module billing --type domain --storage sql
arx make:module notifications --type integration --storage none --depends billing
arx module:graph --format json
arx module:validate
arx doctor
```

گراف مورد انتظار `{"billing": [], "notifications": ["billing"]}` است. فلش Mermaid از مصرف‌کننده به وابستگی است. graph و list ماژول‌های غیرفعال را هم از روی سورس بررسی می‌کنند.

دستور init هسته، قالب‌ها، تغییر اولیه دیتابیس، تست‌های پایه، فایل قفل، راهنماهای دو زبانه و تنظیمات استقرار را منتقل می‌کند. ماژول‌های محصول، تغییرات بعدی دیتابیس، .env و تاریخچه گیت منتقل نمی‌شوند. نصب وابستگی‌ها جداست.

Generator فایل‌ها را انحصاری ایجاد می‌کند. در صورت خطای عادی نوشتن یا قالب‌بندی، فایل‌های تازه همان عملیات پاک می‌شوند. اگر Ruff در PATH موجود باشد، importها مرتب و فایل‌های Python قالب‌بندی می‌شوند. عملیات تولید، به‌خصوص Migration، را پشت سر هم انجام دهید.

## اعتبارسنجی

Validator سینتکس Python، Manifest صریح، وابستگی حلقوی و مفقود، ساختار فایل، تداخل Routeهای صریح، importهای نسبی و مطلق، مرز public بین ماژول‌ها و وجود متدهای async قرارداد Repository در Adapter را بررسی می‌کند. نبود جفت تست هشدار است. کنترل یک ماژول فقط فایل‌های همان ماژول و گراف کلی را می‌بیند. برای تداخل میان همه ماژول‌ها بدون نام اجرا کنید. اعتبارسنجی استاتیک تضمین رفتار، امضای دقیق متدها، import پویا یا امنیت Tenant نیست.

doctor همچنین سازگاری موتور ماژول‌های فعال و ساخت OpenAPI را بررسی می‌کند. کد پروژه را import می‌کند؛ تنها در سورس قابل اعتماد اجرا شود. Lifespan و اتصال واقعی دیتابیس را اجرا نمی‌کند. برای اتصال از /ready استفاده کنید.

در پروژه خالی پیام‌های OK: 0 modules و OK: application, configured modules and OpenAPI (offline) طبیعی‌اند. کد خروج موفق ۰، خطای مدیریت‌شده ۱ و خطای پارامتر ۲ است. خطاهای مدیریت‌نشده کتابخانه یا import نیز ممکن است خروج غیرصفر بدهند.

مرجع سورس arx_cli/main.py، generate.py، validate.py و templates/*.tpl است. برای راهنمای امنیت، توسعه ماژول، دیتابیس، تست و استقرار به [فهرست مستندات](../../README.md#documentation) مراجعه کنید.

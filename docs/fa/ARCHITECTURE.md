# معماری و قواعد وابستگی

[مدیریت هسته و تغییرات دیتابیس](CORE.md) · مسیرهای kernel در پروژه‌های جدید داخل بستهٔ نصب‌شده‌اند. برای اجرای هر دو تاریخچهٔ SQL از `arx migrate` استفاده کن.

این راهنما حالت پیش‌فرض را توضیح می‌دهد. برای تغییر رفتار احراز هویت، دسترسی به داده و اجرای کارها [امکانات اختیاری](EXTENSIONS.md) را ببینید.

[English](../ARCHITECTURE.md) · [صفحه اصلی](../../README.md)

ArxMod نسخه ۰٫۳ یک Modular Monolith با Port در Application و Adapter در Infrastructure است. CLI ابزار توسعه است و ماژول‌های تولیدی برای اجرا به آن وابسته نیستند.

```mermaid
flowchart TD
    A["api_server:app"] --> B["create_app"]
    B --> C["Module registry"]
    B --> D["Lifespan"]
    C --> E["Module routers"]
    D --> F["Persistence factory"]
    F --> G["PostgreSQL / MySQL"]
    F --> H["MongoDB"]
    F --> I["Redis"]
```

App Factory تنظیمات، لاگ، ترتیب وابستگی، خطاها، Middleware، Route و OpenTelemetry اختیاری را آماده می‌کند. در Lifespan یک Backend ساخته و روی app.state.backend قرار می‌گیرد. PortableStore روی app.state.store و مقدار None روی app.state.authenticate ثبت می‌شوند. AsyncExitStack ابتدا ماژول‌های وابسته را بالا می‌آورد و به ترتیب معکوس جمع می‌کند؛ در شکست Hook بعدی نیز منابع قبلی بسته می‌شوند. Startup به خودی خود Migration یا بررسی کامل اتصال انجام نمی‌دهد.

## گردش یک درخواست

```mermaid
flowchart TD
    R["Request"] --> M["Middleware"] --> H["Router"]
    H --> A["Principal dependency"]
    H --> C["Controller"] --> S["Service"] --> P["Repository Protocol"]
    I["Infrastructure Adapter"] -.-> P
    I --> D["Database"]
    C --> O["ApiResponse[T]"]
```

Dependency تولیدشده HTTP در هر درخواست با app.state، Adapter و Service و Controller را می‌سازد. Service فقط Record و Repository Protocol را می‌شناسد. Controller خطاهای رکورد ناموجود و ورودی نامعتبر را به HTTP تبدیل می‌کند. Record حتی در قالب Domain مبتنی بر Pydantic است. رفتار دامنه، Entity و Policy واقعی بر اساس نیاز محصول اضافه می‌شود.

## قرارداد ماژول

پوشه‌ای با نام معتبر Python که با نقطه یا زیرخط آغاز نشود از modules کشف می‌شود. CLI قواعد نام سخت‌گیرانه‌تری دارد. ماژول فعال باید module.py شامل نمونه Module هم‌نام با پوشه داشته باشد.

| ویژگی | پیش‌فرض | نقش |
| --- | --- | --- |
| name | اجباری | شناسه |
| router | None | APIRouter تخت زیر /api/v1 |
| dependencies | () | نام ماژول‌هایی که باید جلوتر بالا بیایند |
| lifespan | None | تابع با ورودی FastAPI و Async Context Manager |
| load_models | None | تابع همگام واردکردن مدل‌ها در Alembic |
| public | False | عمومی بودن کل Router |

ترتیب به صورت توپولوژیک با پیمایش مرتب تعیین می‌شود. نام تکراری، چرخه، وابستگی مفقود و نام ناشناخته در ENABLED_MODULES باعث خطا هستند. Route غیر از APIRoute پذیرفته نمی‌شود. روش HTTP و مسیر بعد از جایگزینی پارامترها با {} برای تداخل بررسی می‌شوند؛ تداخل مبهم مسیر ثابت و پویا به بازبینی نیاز دارد.

## جهت وابستگی

| لایه | مسئولیت | وابستگی پیشنهادی |
| --- | --- | --- |
| domain | قواعد و خطای دامنه | کتابخانه استاندارد و انواع دامنه |
| application | Use Case، DTO و Port | دامنه و قرارداد پایدار |
| infrastructure | ORM، Driver، API بیرونی | Port و ابزار زیرساخت |
| http | Validation، Controller، Route و DI | Application و اتصال Adapter |
| module.py | ترکیب وابستگی و Lifecycle | لایه‌های ماژول خود |
| public.py | API عمومی بین ماژول‌ها | DTO و قرارداد پایدار |

ماژول دیگر را فقط از modules.NAME.public وارد و NAME را در dependencies اعلام کنید. Application و Domain را مستقل از FastAPI، ORM و Driver نگه دارید. برای چند عملیات اتمیک SQL یک مرز Transaction در Use Case تعیین کنید. تست معماری و Validator بخشی از این قواعد را enforce می‌کنند؛ رفتار و import پویا نیازمند تست‌اند. برای استفاده ابزار استاتیک، Manifest را به صورت Module(...) با آرگومان‌های صریح نگه دارید.

## قرارداد HTTP

Envelope شامل status از نوع bool، message رشته، data تایپ‌دار یا null و code عددی (پیش‌فرض ۲۰۰) است. وضعیت HTTP جداگانه تنظیم می‌شود. Validation فقط موقعیت فیلد و نوع خطا را برمی‌گرداند. HTTPException هدرهایش را حفظ می‌کند. خطای ناشناخته جزئیات را پنهان و کلاس خطا و شناسه درخواست را ثبت می‌کند. X-Request-Id با الگوی [a-zA-Z0-9._:-] و طول ۱ تا ۱۰۰ پذیرفته می‌شود و در غیر این صورت UUID ساخته می‌شود. X-API-Version همان v1 است. OpenAPI انواع پاسخ موفق را دارد؛ در صورت نیاز پاسخ خطا را در routes صریح مستند کنید.

مرجع کد kernel/app.py، kernel/modules/registry.py، kernel/persistence/ports.py، factory.py، kernel/http و kernel/security است.

# توسعه ماژول و مثال‌های عملی

این راهنما حالت پیش‌فرض را توضیح می‌دهد. برای تغییر رفتار احراز هویت، دسترسی به داده و اجرای کارها [امکانات اختیاری](EXTENSIONS.md) را ببینید.

[English](../MODULE_DEVELOPMENT.md) · [صفحه اصلی](../../README.md)

قالب simple برای قابلیت ساده، domain برای قواعد تجاری پیچیده و integration برای مرز سرویس خارجی است. حالت store قرارداد مشترک تک‌کلیدی دارد و sql برای توسعه Query رابطه‌ای مناسب است. Generator نقطه آغاز است و قواعد واقعی کسب‌وکار باید تکمیل شوند.

## مثال ۱ — مخاطب قابل انتقال

روی پروژه و دیتابیس توسعه جدا اجرا کنید. تنها برای نمایش محلی Router را عمومی می‌کنیم.

```bash
arx make:module demo_contacts --storage store --crud --public --dry-run
cat >/tmp/demo-contacts.json <<'JSON'
{"name":"str","active":"bool"}
JSON
arx make:module demo_contacts --storage store --schema /tmp/demo-contacts.json --public
arx module:validate demo_contacts
pytest -q modules/demo_contacts
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

ترمینال دوم:

```bash
URL=http://127.0.0.1:8000/api/v1/demo_contacts
curl -i -X POST "$URL" -H 'Content-Type: application/json' -d '{"name":"Vahid","active":true}'
curl -i -X PUT "$URL/demo1" -H 'Content-Type: application/json' -d '{"name":"سلام","active":true}'
curl -i "$URL/demo1"
curl -i -X DELETE "$URL/demo1"
curl -i "$URL/demo1"
```

وضعیت مورد انتظار به‌ترتیب 201، 200، 200، 200، 404 است. POST یک کلید تصادفی مستقل در data.key برمی‌گرداند؛ در صورت نیاز رکورد نمونه را با همان کلید حذف کنید. PUT و GET روی demo1 کار می‌کنند. پس از آزمایش، پروژه نمونه را کنار بگذارید یا Router را خصوصی و قواعد امنیت و کسب‌وکار را تکمیل کنید. با تغییر DATABASE_URL و آماده‌سازی DB خالی سازگار می‌توانید همین چرخه را بر موتور دیگر اجرا کنید؛ داده قبلی منتقل نمی‌شود.

ساختار تولیدی store:

```text
modules/demo_contacts/
  __init__.py
  module.py
  public.py
  application/
    dto.py
    ports.py
    service.py
  infrastructure/
    repository.py
  http/
    schemas.py
    controllers.py
    deps.py
    routes.py
  tests/
    test_service.py
    test_api.py
  README.md
```

زیرپوشه‌ها __init__.py هم دارند. module.py Manifest، public.py خروجی عمومی Record، dto.py مدل Pydantic، ports.py رابط async و service.py تبدیل JSON و سقف داده است. Repository کلید را با نام ماژول prefix می‌کند. Schemas همان Record را ارائه می‌دهد. deps.py اتصال Adapter، Service و Controller را انجام می‌دهد. تست‌ها از Mock و Router مستقل استفاده می‌کنند.

## مثال ۲ — ماژول Domain روی SQL

```bash
arx make:module invoices --type domain --storage sql --crud
arx module:validate invoices
alembic heads
alembic upgrade head --sql
pytest -q modules/invoices
```

جدول و Revision ثابت تولیدشده را کنترل کنید و سپس در DB توسعه python -m kernel.migrate بزنید. حالت sql موتور دیگر را در Startup رد می‌کند. Record در domain/entities.py و DTO ارجاع به آن است. رفتار واقعی فاکتور، وضعیت‌ها، ارز و مالکیت را قبل از استفاده مالی پیاده کنید. make:model مدل مستقل می‌سازد و نیاز به load_models و Migration بازبینی‌شده دارد. برای چند عملیات اتمیک Use Case و Session واحد SQL.transaction() طراحی کنید.

## مثال ۳ — اتصال سرویس بیرونی

```bash
arx make:module notifications --type integration --storage none --depends invoices
arx module:graph
pytest -q modules/notifications
```

Gateway متد async exchange(message) -> str دارد. ClientAdapter تابع async انتقال می‌گیرد. نمونه تست:

```python
from modules.notifications.application.gateway import dispatch
from modules.notifications.infrastructure.client import ClientAdapter


async def fake_transport(message: str) -> str:
    return f"accepted:{message}"


async def test_notification():
    assert await dispatch(ClientAdapter(fake_transport), "demo") == "accepted:demo"
```

برای سرویس واقعی Transport با اعتبارسنجی، timeout، Retry، Idempotency، کنترل نرخ و ترجمه خطا اضافه کنید. Ping پیش‌فرض به Gateway متصل نیست. رفتار واقعی را پس از پیاده‌سازی از مسیر خصوصی ارائه دهید.

## تزریق وابستگی و ساخت دستی

برای ساخت دستی modules/example/__init__.py و module.py ایجاد کنید. این نمونه Store را مستقیم تزریق می‌کند.

```python
from typing import Annotated

from fastapi import APIRouter, Depends

from kernel.http.deps import get_store
from kernel.http.response import ApiResponse
from kernel.modules.registry import Module
from kernel.persistence.ports import Store

router = APIRouter(prefix="/example")


@router.get("/record")
async def read(store: Annotated[Store, Depends(get_store)]) -> ApiResponse[str]:
    return ApiResponse[str](data=await store.get("example:1"))


module = Module(name="example", router=router)
```

در منطق غیرساده Repository Protocol به Service تزریق شود و Dependency HTTP ترکیب Adapter را انجام دهد. برای API بین ماژول‌ها public.py را پایدار نگه دارید. مثلاً notifications وابستگی invoices دارد و از modules.invoices.public وارد می‌کند. Lifespan می‌تواند سرویس ثبت کند و در finally منابع خارجی را ببندد.

## چرخه توسعه

۱. قالب و Storage و وابستگی را مشخص و Dry Run بزنید.
۲. تولید و بررسی ساختار و ثبت تغییرات در Git.
۳. پیاده‌سازی قواعد دامنه، DTO، قرارداد و Adapter.
۴. احراز هویت، کنترل مجوز و مالکیت داده در هر عملیات.
۵. بازبینی Migration و تست Rollback، Concurrency، خطا و دسترسی غیرمجاز.
۶. اجرای Validator، Doctor، Ruff، Mypy و تست؛ بررسی /ready روی DB واقعی ایزوله.
۷. استقرار با مرحله مستقل Migration.

جداسازی Tenant، جست‌وجو، Authorization Policy و Queue در قالب تولیدی وجود ندارند. برای منطق تجاری هسته را تغییر ندهید. [راهنمای معماری](ARCHITECTURE.md) و [جدول CLI](CLI.md) را ببینید.

# امنیت و توسعه احراز هویت

این راهنما حالت پیش‌فرض را توضیح می‌دهد. برای تغییر رفتار احراز هویت، دسترسی به داده و اجرای کارها [امکانات اختیاری](EXTENSIONS.md) را ببینید.

[English](../SECURITY.md) · [صفحه اصلی](../../README.md)

Router ماژول خصوصی به‌صورت پیش‌فرض Depends(require_principal) دارد. بدون Provider یا با خروجی None، پاسخ 401 همراه WWW-Authenticate: Bearer است. Principal یک dataclass ثابت با subject رشته‌ای و permissions از نوع frozenset[str] است. require_permission(code) عضویت دقیق را می‌سنجد و در صورت نبود مجوز 403 می‌دهد. مجوز Admin ضمنی ندارد. Module(public=True) تمام Router را عمومی می‌کند. مسیرهای سلامت و OpenAPI خارج از این محدودیت هستند.

```python
from fastapi import APIRouter, Depends

from kernel.security import require_permission

router = APIRouter(prefix="/reports")


@router.get("", dependencies=[Depends(require_permission("reports.read"))])
async def reports():
    return {"reports": []}
```

Provider واقعی در Lifespan ماژول هویت ثبت می‌شود و Request را گرفته، Principal یا None برمی‌گرداند. خودش باید اعتبارنامه را بررسی و مجوز را از منبع معتبر دریافت کند. نمونه ترکیب زیر تابع verify واقعی را تزریق می‌کند.

```python
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from kernel.security import Principal


def identity_lifespan(verify: Callable[[Request], Awaitable[Principal | None]]):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.authenticate = verify
        try:
            yield
        finally:
            app.state.authenticate = None

    return lifespan
```

identity_lifespan(verified_provider) را به عنوان lifespan ماژول هویت استفاده کنید و ماژول‌های مصرف‌کننده را وابسته به آن اعلام کنید. هدر دلخواه کاربر یا محتوای خام Token معتبر محسوب نمی‌شود. در تست می‌توان Provider جعلی صریح تزریق کرد.

## تنظیمات و موارد ایمنی

- CORS_ORIGINS پیش‌فرض [] است. نمونه `CORS_ORIGINS=["https://app.example.org"]`. فقط با فهرست غیرخالی Middleware افزوده می‌شود. credentials فعال نیست؛ روش‌های GET، POST، PUT، PATCH، DELETE و هدرهای Authorization، Content-Type و X-Request-Id مجازند. CORS جایگزین کنترل دسترسی نیست.
- TLS، محل امن Secret، حساب دیتابیس با حداقل دسترسی و حساب مجزای Migration را تنظیم کنید. SecretStr در نمایش متعارف تنظیمات URL را ماسک می‌کند ولی ابزار ثبت Exception و Log خارجی نیاز به تنظیم دارند.
- Validation ورودی خام را برنمی‌گرداند و 500 جزئیات را پنهان می‌کند. اطلاعات حساس را در HTTPException، Log، Trace و Request ID قرار ندهید. در Gateway دسترسی به docs و health را طبق نیاز محدود کنید.
- CRUD خصوصی تولیدشده فقط احراز هویت را الزامی می‌کند. مجوز در سطح عملیات، مالکیت رکورد، محدوده Tenant، واگذاری Role، Audit و محدودیت نرخ و تست منفی باید تکمیل شوند. CRUD عمومی فقط برای نمونه کنترل‌شده مناسب است.

## خارج از نسخه فعلی

صدور و اعتبارسنجی JWT، Refresh Token، Password Hash، پنل مدیریت کاربر و نقش، ابطال Session، Rate Limiter، Secrets Manager و Audit Log آماده وجود ندارند. این قابلیت‌ها در ماژول‌های محصول طراحی می‌شوند. در SaaS شناسه Tenant باید سمت سرور اعتبارسنجی و در هر عملیات داده enforce شود؛ صرف پیشوندگذاری برای جداسازی کافی نیست. قبل از انتشار عمومی بازبینی امنیت انجام دهید.

مرجع kernel/security/__init__.py، kernel/app.py، kernel/config.py و kernel/http است.

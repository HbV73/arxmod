# خدمات عمومی نسخه ۰٫۵

[English](../SERVICES.md) · [خانه](../../README.md)

برای ارتقا Patch را روی نسخه تمیز ۰٫۴ اعمال کنید. وابستگی پایتون جدیدی لازم نیست. دیتابیس اصلی و امکانات قبلی حفظ می‌شوند. همه قابلیت‌های جدید در ابتدا خاموش‌اند. موارد لازم را به همان فهرست FEATURES در .env اضافه کنید و برنامه و پردازشگر را دوباره اجرا کنید. SQLite نسخه ۳٫۳۵ به بالا لازم است.

```dotenv
FEATURES=["accounts","cache","files","audit","notifications","rate_limit"]
OPEN_REGISTRATION=false
SERVICES_PATH=.arx-services.sqlite3
ACCESS_SECONDS=900
SESSION_SECONDS=604800
REQUESTS_PER_MINUTE=120
AUTH_PER_MINUTE=20
FILE_LIMIT=5242880
```

## حساب و نشست کاربر

برای آزمایش محلی در پروژه تک‌سازمانی موقتاً OPEN_REGISTRATION=true بگذارید. برنامه را اجرا کنید. در ترمینال دوم درخواست‌های نمونه را اجرا کنید و پیش از فراخوانی me مقدار access_token خروجی ورود را در متغیر ACCESS_TOKEN بگذارید. رمز نمونه فقط برای آزمایش محلی است. در استقرار واقعی از HTTPS استفاده کنید.

```bash
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

```bash
base=http://127.0.0.1:8000/api/v1/auth
curl -X POST "$base/register" -H 'Content-Type: application/json' -d '{"username":"demo","password":"demo-local-only-8291"}'
curl -X POST "$base/login" -H 'Content-Type: application/json' -d '{"username":"demo","password":"demo-local-only-8291"}'
curl "$base/me" -H "Authorization: Bearer $ACCESS_TOKEN"
```

| HTTP | /api/v1/auth | JSON | Bearer |
| --- | --- | --- | --- |
| POST | /register | username, password | — |
| POST | /login | username, password | — |
| POST | /refresh | refresh_token | — |
| GET | /me | — | ✓ |
| POST | /logout | — | ✓ |
| POST | /logout-all | — | ✓ |
| POST | /password | password, new_password | ✓ |
| POST | /reset | token, new_password | — |

ثبت‌نام پیش‌فرض بسته است و در حالت چندسازمانی امکان بازکردن آن وجود ندارد. نام کاربری در کل پروژه یکتا و نسبت به بزرگی حروف بی‌تفاوت است و ۳ تا ۱۲۸ حرف انگلیسی، رقم یا نویسه ._@+- می‌پذیرد. رمز ۱۲ تا ۲۵۶ نویسه‌ای با scrypt و نمک تصادفی ذخیره می‌شود. حساب عمومی نقشی ندارد. ورود access_token و refresh_token و token_type و expires_in بر حسب ثانیه می‌دهد. هر تمدید هر دو توکن قبلی را باطل می‌کند. درخواست تمدید یک نشست را هم‌زمان نفرستید. تمدید سقف عمر نشست را تغییر نمی‌دهد. logout یک نشست و logout-all همه نشست‌ها را می‌بندد. تغییر نقش یا رمز، بازیابی و غیرفعال‌سازی حساب همه نشست‌ها و کد بازیابی را باطل می‌کند.

در کد مورد اعتماد سرور پس از تأیید عضویت از await app.state.accounts.create(username, password, org="acme", roles=("editor",)) با tenancy و rbac و ROLE_PERMISSIONS استفاده کنید. در حالت تک‌سازمانی org را حذف کنید. توابع مدیریتی set_active(uid, False) و set_roles(uid, ("editor",)) و reset_token(uid) با await اجرا می‌شوند. کد بازیابی ۱۵ دقیقه اعتبار دارد و یک بار مصرف است. وظیفه تأیید مالک و رساندن خصوصی کد با محصول است. آن را در پاسخ عمومی برنگردانید. توکن سرویس قبلی با auth و AUTH_TOKENS کار می‌کند. مسیرهای auth رزرو شده‌اند. مجوز عملیات تجاری را با require_permission تعیین کنید.

## استفاده در ماژول

مالک را از Principal حاصل از Depends(require_principal) بگیرید. در حالت چندسازمانی نمونه را داخل مسیر احرازشده ماژول یا کار دارای زمینه سازمان اجرا کنید. این توابع را مستقیم به درخواست عمومی وصل نکنید.

```python
async def example(request, user):
    services = request.app.state
    uid = user.subject
    await services.cache.set(uid + ":summary", "ready", ttl=60)
    value = await services.cache.get(uid + ":summary")
    await services.cache.delete(uid + ":summary")
    key = await services.files.put(uid, b"example")
    data = await services.files.get(uid, key)
    await services.files.delete(uid, key)
    message = await services.notifications.send(uid, "Ready")
    inbox = await services.notifications.list(uid)
    await services.notifications.mark_read(uid, message)
    await services.audit.record(uid, "summary.viewed")
    return value, data, inbox
```

کش برای متن تا یک مگابایت است. مقدار منقضی خوانده نمی‌شود و هنگام نوشتن پاک می‌شود. فایل با شناسه تصادفی و سقف اولیه پنج مگابایت داخل دیتابیس محلی ثبت می‌شود. اندازه و نوع فایل را پیش از دریافت کامل بررسی کنید. اعلان فقط داخل برنامه است. notifications.list و audit.recent حداکثر صد ردیف جدید می‌دهند. برای صفحه بعد شناسه آخر را به before بدهید. گزارش فعالیت را فقط در اختیار افراد مجاز بگذارید. روش درخواست، قالب مسیر، کد پاسخ، زمان و کاربر شناسایی‌شده ثبت می‌شود. ورود و درخواست ناشناس در بخش عمومی ثبت می‌شوند. بدنه درخواست ثبت نمی‌شود. اطلاعات حساس در نام رویداد ننویسید.

محدودیت هر IP در بازه ثابت یک‌دقیقه‌ای اعمال می‌شود. درخواست POST حساب حتی بدون rate_limit سقف جدا دارد. آدرس کاربر را فقط از پراکسی مورد اعتماد بپذیرید. مسیرهای سلامت مستثنا هستند. پاسخ ۴۲۹ زمان انتظار را در Retry-After می‌دهد. فایل SERVICES_PATH را روی یک سرور در مسیر خصوصی و پایدار خارج از ریشه وب قرار دهید. مسیر برنامه و پردازشگر یکسان باشد. در Compose عملیاتی این فایل روی فضای پایدار قرار می‌گیرد. پشتیبان‌گیری، بازیابی و پاکسازی دوره‌ای را برنامه‌ریزی کنید. گزارش فعالیت در برابر دستکاری مستقیم دیتابیس محافظت نمی‌شود. اتصال به فضای ابری، پیامک یا ایمیل همراه این نسخه نیست. برای بازگشت، پردازشگر را متوقف و نسخه کد و تنظیمات قبلی را بازیابی کنید و فایل خدمات را جدا نگه دارید. یک فایل را بین محصولات یا حالت‌های مختلف چندسازمانی مشترک نکنید.

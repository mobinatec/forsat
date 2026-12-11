# توسعه محلی

## پیش‌نیازها
- Docker و Docker Compose
- یا Python 3.12 برای اجرای مستقیم API

## اجرای سرویس‌ها
از ریشه مخزن:
```bash
docker compose up --build
```

- API: http://localhost:58000
- مستندات API: http://localhost:58000/docs
- PostgreSQL: localhost:55432
- Redis: localhost:56379

رمزهای موجود در Compose صرفاً برای توسعه محلی هستند و نباید در محیط عملیاتی استفاده شوند.

## اجرای تست‌ها
```bash
cd backend
python -m pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

## احراز هویت OTP
1. درخواست کد: `POST /api/v1/auth/otp/request` با بدنه `{"phone":"+989120000000"}`
2. تأیید: `POST /api/v1/auth/otp/verify` با شماره و کد؛ پاسخ شامل access token است.
3. برای APIهای محافظت‌شده، توکن را در هدر `Authorization: Bearer <token>` بفرستید.

کد یک‌بارمصرف به‌صورت HMAC ذخیره می‌شود، پس از انقضا یا پنج تلاش ناموفق قابل استفاده نیست و هر شماره در هر ۱۵ دقیقه حداکثر سه بار می‌تواند درخواست کد کند. توکن دسترسی ۳۰ دقیقه اعتبار دارد.

### اتصال کاوه‌نگار
ارسال OTP با Verify Lookup کاوه‌نگار انجام می‌شود. در پنل کاوه‌نگار یک الگوی پیامکی تأییدشده بسازید که متغیر اصلی آن `%token%` باشد و نام دقیق الگو را در `KAVENEGAR_OTP_TEMPLATE` قرار دهید. کلید API را فقط در secret/environment سرور با نام `KAVENEGAR_API_KEY` ذخیره کنید؛ آن را در Git، فایل‌های قابل انتشار یا گفتگو قرار ندهید.

در محیط عملیاتی:
- `ENVIRONMENT=production`
- `OTP_DEBUG_RESPONSE=false`
- `KAVENEGAR_API_KEY` و `KAVENEGAR_OTP_TEMPLATE` باید تنظیم شده باشند.
- درخواست OTP فقط پس از پذیرش پیام توسط API کاوه‌نگار موفق اعلام می‌شود؛ در صورت خطا، چالش غیرفعال می‌شود و کد در پاسخ افشا نمی‌شود.
- محدودیت فعلی درخواست OTP بر اساس شماره تلفن است. پیش از انتشار عمومی، محدودسازی مستقل بر اساس IP و پایش سوءاستفاده نیز باید اضافه شود.

برای آزمایش عملی، از شماره‌ای که مجاز به دریافت پیامک است استفاده کنید و ابتدا ارسال، سپس تأیید کد و دریافت access token را بررسی کنید.


## نمونه‌کار متخصص
- متخصص وارد حساب می‌شود، پروفایل متخصص را ایجاد می‌کند و از بخش «مدیریت نمونه‌کارهای من» عکس یا ویدئو بارگذاری می‌کند.
- فرمت‌های مجاز: JPEG، PNG، WebP، MP4 و WebM؛ سقف عکس ۱۰ مگابایت و سقف ویدئو ۸۰ مگابایت است؛ هر متخصص حداکثر ۶۰ آیتم نمونه‌کار می‌تواند ثبت کند.
- سرور امضای باینری فایل را بررسی می‌کند و به MIME اعلام‌شده از سمت کلاینت اعتماد نمی‌کند. فایل‌ها با نام تصادفی ذخیره می‌شوند.
- متادیتا در PostgreSQL و فایل‌ها در مسیر `MEDIA_ROOT` نگهداری می‌شوند. در Docker Compose مسیر `/app/media` روی volume مستقل `forsat_media_data` قرار دارد.
- مسیرهای `/media/{file_name}` عمومی هستند، چون نمونه‌کارهای منتشرشده بخشی از پروفایل عمومی متخصص‌اند؛ دسترسی مدیریت، ویرایش و حذف فقط برای مالک پروفایل مجاز است.
- اگر API پشت Nginx قرار دارد، محدودیت بدنهٔ درخواست را متناسب با سقف ویدئو (حداقل `client_max_body_size 85m`) تنظیم کنید.
- برای استقرار چندنمونه‌ای/مقیاس کشوری، `MEDIA_ROOT` را به فضای شیءگرا (S3-compatible) با CDN، اسکن بدافزار، تبدیل تصویر/ویدئو و سیاست نگهداری متصل کنید. volume محلی برای یک نمونهٔ نمایشی/تک‌سرور مناسب است، نه معماری نهایی توزیع‌شده.


## Production service catalog and demo directory

After migrations, deployment idempotently seeds the four-level public taxonomy and 40 clearly labelled demo specialist accounts with provider-owned service listings. Every demo specialist's public name ends in «نمونه» and the profile text states that its identity, history, location, and services are synthetic.

The demo seed creates no customer accounts, orders, quotes, reviews, or fake transactions. Demo accounts have no phone number and cannot log in. The operation is safe to rerun and does not overwrite unrelated user accounts.

To run manually from `backend/`:

```bash
python -m scripts.seed_catalog
python -m scripts.seed_demo
```

The public directory may show these explicitly labelled profiles for demonstration. They must not be presented as real identity-verified professionals.

## Request lifecycle and dispatch modes

The customer app supports four request modes:

- `immediate`: requires customer latitude/longitude and appears in the inbox of online specialists with an active service in the requested category. The first eligible provider to accept wins; the order row is locked during acceptance.
- `marketplace`: eligible providers can submit quotes. Customers compare the submitted quotes and accept one; the accepted quote becomes the agreed price.
- `selected`: the request is addressed to the provider who owns the selected service. Other providers cannot quote or accept it.
- `scheduled`: the customer selects a visit time for the provider attached to the selected service.

Providers can switch their order-acceptance availability through `PATCH /api/v1/providers/me/availability`. Incoming requests are available at `GET /api/v1/provider/orders/incoming`, and immediate acceptance uses `POST /api/v1/orders/{order_id}/accept`.

Customer coordinates are stored on the order and shown in the provider inbox and admin order view. Providers can define service areas and share live GPS location only with explicit consent while their workspace is active; the browser stops watching when the workspace closes. Nearby service discovery uses PostGIS distance calculations when coordinates are supplied. Route-based ETA, background tracking after the workspace closes, and push notifications are not implemented. Immediate dispatch still uses category eligibility and provider availability rather than a distance-ranked routing engine.

The admin API exposes `GET /api/v1/admin/orders` and `GET /api/v1/admin/overview`; the admin web UI's orders page and overview KPIs consume these live endpoints. Pricing configuration and content management use live database-backed admin APIs. The finance panel remains intentionally non-operational until a payment provider is selected, merchant credentials are configured, and the payment, refund, double-entry ledger, and provider settlement flows are implemented. A CRM workflow is not implemented.

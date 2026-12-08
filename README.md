# فرصت (Forsat)

پلتفرم جامع ثبت سفارش و ارائه خدمات آنلاین و حضوری.

## وضعیت پروژه
این مخزن هسته مستقل پروژه فرصت است. توسعه روی شاخه‌های کاری انجام می‌شود و شاخه `main` تا زمان عبور از آزمون‌ها پایدار می‌ماند.

## معماری نسخه اول
- Backend: Python 3.12 + FastAPI
- Database: PostgreSQL + PostGIS
- Migrations: Alembic
- Cache/Queue: Redis (در مرحله بعد)
- Mobile: Flutter (مرحله بعد)
- Admin: React + TypeScript (مرحله بعد)
- Deployment: Docker Compose مستقل از سایر سامانه‌ها

## شروع Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## پایگاه داده و مهاجرت
برای اجرای محلی کامل:
```bash
docker compose up --build
```
سرویس API پیش از بالا آمدن، `alembic upgrade head` را اجرا می‌کند. اجرای دستی:
```bash
cd backend
alembic upgrade head
```
اگر دیتابیس قدیمی قبلاً با اسکریپت اولیه `database/init.sql` ساخته شده و جدول‌ها موجودند، مهاجرت اولیه با بررسی وجود جدول‌ها، ساختارهای جدید را اضافه می‌کند و داده‌های فعلی را حذف نمی‌کند.

سلامت سرویس: `GET /health`
وضعیت API: `GET /api/v1/status`

## اصول اجرایی
- رابط و محتوای محصول فارسی و RTL خواهد بود.
- شماره تلفن با قالب بین‌المللی ذخیره می‌شود.
- مبالغ در پایگاه داده به ریال و در رابط کاربری به تومان نمایش داده می‌شوند.
- اطلاعات مکانی با PostGIS نگهداری می‌شوند.
- هیچ سرویس، دیتابیس، شبکه یا مسیر استقرار پروژه‌های دیگر تغییر نمی‌کند.

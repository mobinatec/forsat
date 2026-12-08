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

## قواعد شاخه‌ها
- توسعه روی شاخه‌های کاری مانند `codex/*`
- ادغام به `main` فقط پس از بررسی تغییرات و موفقیت CI
- اطلاعات محرمانه فقط در Secretهای محیط اجرا نگهداری شوند.

# اپ اندروید فرصت

اپ Flutter فارسی و راست‌چین برای نسخه آزمایشی فرصت.

## امکانات نسخه آغازین
- ورود با شماره موبایل و OTP
- نگهداری access token در Android Keystore از طریق flutter_secure_storage
- مشاهده دسته‌بندی‌ها و فهرست خدمات
- جست‌وجوی خدمت و فیلتر دسته‌بندی
- ثبت درخواست خدمت
- مشاهده درخواست‌های ثبت‌شده کاربر

## اجرا
از پوشه mobile:

```bash
flutter create --platforms android --project-name forsat_mobile .
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:58000
```

10.0.2.2 آدرس میزبان سیستم از داخل Android Emulator است. برای گوشی واقعی، API_BASE_URL را به IP شبکه محلی سیستم میزبان و پورت 58000 تغییر دهید و دسترسی فایروال را بررسی کنید.

در محیط توسعه، backend فعلی کد OTP را در پاسخ آزمایشی برمی‌گرداند. برای انتشار عملیاتی باید درگاه پیامک واقعی و HTTPS پیکربندی شوند.

## APK
Workflow با نام Android Mobile Build، APK را به‌صورت GitHub Actions Artifact منتشر می‌کند.

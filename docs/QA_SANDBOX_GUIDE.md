# Forsat isolated QA sandbox

This is a remotely accessible test environment, isolated from production. It has its own PostgreSQL database, Redis instance, media storage and private onboarding storage. It never mounts, connects to, or imports production data.

## Public QA environment

After a successful production deployment, **Deploy Forsat QA** automatically deploys the isolated stack on the same host and configures the existing edge proxy. It obtains a dedicated Let's Encrypt certificate for:

- Website: https://test.forsat.mobinatec.ir/
- Admin panel: https://test.forsat.mobinatec.ir/admin/
- API: https://test.forsat.mobinatec.ir
- Health: https://test.forsat.mobinatec.ir/health

The deployment verifies the HTTP-01 challenge route, TLS certificate, website, admin SPA, API, passwordless QA login and QA admin login. It does not modify the production Forsat virtual host. The QA web container joins the existing edge network; database, Redis, media and private documents use separate QA volumes. Database and Redis ports are bound only to loopback.

The successful **Deploy Forsat QA** workflow publishes two short-lived artifacts:
- `Forsat-QA-Access`: QA admin email and password; available for one day.
- `Forsat-QA-Android-APK`: release APK built with `API_BASE_URL=https://test.forsat.mobinatec.ir`; available for 30 days.

Download them from the corresponding GitHub Actions run. Admin email: `qa-admin@forsat.local`. The QA admin password rotates on each QA deployment, so use the latest access artifact. Do not reuse these credentials in production.

## QA capabilities

- Passwordless test login for non-admin customer/provider accounts using valid E.164 numbers. No SMS is sent.
- Separate QA admin login for reviewing provider identity documents.
- Wallet sandbox top-ups, simulated card success/failure, escrow holds, refunds before work starts, and provider ledger settlement.
- Mandatory sandbox checkout before starting/completing a paid order.
- In-app call signaling and WebRTC audio support.
- Persistent QA media and private provider-document storage.

Kavenegar credentials are intentionally empty. OTP debug responses are disabled. Admin MFA is disabled only for this disposable QA environment. No real money is charged or paid.

## End-to-end test sequence

1. Install the QA APK on a customer phone and a separate provider phone. Use different valid E.164 numbers; no OTP is sent.
2. On the provider phone, complete onboarding. Use the QA admin panel to review/approve identity documents; add an active service, set service areas and turn availability on.
3. As the customer, create marketplace, selected-provider, scheduled or immediate requests.
4. As the provider, accept an immediate/selected request or submit a quote for a marketplace request.
5. As the customer, compare quotes, accept one and verify the agreed price/order status.
6. Verify unpaid work cannot start. Add sandbox wallet balance or choose the simulated card gateway. Test insufficient balance, simulated failure and success.
7. Verify successful checkout moves the amount into escrow and duplicate requests do not create duplicate charges.
8. Start and complete the job as the assigned provider; verify escrow is released exactly once.
9. On a separate accepted but not started order, test refund and verify the customer's sandbox balance is restored and the order is cancelled.
10. After a provider is assigned, initiate an in-app call from the order. The other participant receives an in-app ringing prompt while the app is foregrounded; accept/reject, exchange WebRTC offer/answer/ICE, mute and hang up.
11. Verify a third account cannot view another user's orders, wallet transactions, payment intents, call session or signaling payloads.
12. Exercise support cases, portfolio uploads, service-area changes, document review, provider availability, and customer completion/review flows.

## Local startup

Requirements: Docker Engine and Docker Compose v2.

```bash
chmod +x scripts/qa-up.sh
./scripts/qa-up.sh
```

Local website: `http://127.0.0.1:58180`; admin: `http://127.0.0.1:58180/admin/`; API: `http://127.0.0.1:58100`. The script creates private `.env.qa` secrets on first run. Never commit or share this file. PostgreSQL and Redis are loopback-only. Do not combine this Compose file with production or regular development Compose files.

## Call connectivity limitations

A public STUN server is a basic aid only. For reliable calls across restrictive mobile networks, provision TURN and pass short-lived credentials at build time:

```bash
--dart-define=TURN_SERVER_URL=turns:turn.example.net:5349
--dart-define=TURN_SERVER_USERNAME=<short-lived-username>
--dart-define=TURN_SERVER_CREDENTIAL=<short-lived-credential>
```

Do not bake long-lived TURN credentials into a public APK. Background/terminated-app ringing requires push delivery (e.g. FCM), Android notification channels/full-screen intent policy, and iOS PushKit/CallKit.

## Stop and reset

Stop while preserving QA data:

```bash
docker compose --env-file .env.qa -p forsat-qa -f docker-compose.qa.yml down
```

Delete all QA database/media/private-document data:

```bash
docker compose --env-file .env.qa -p forsat-qa -f docker-compose.qa.yml down -v
```

## Explicit non-goals

- Sandbox top-ups/gateway outcomes are fake ledger entries, not real deposits, card charges, refunds or bank settlement.
- Provider wallet balances are not withdrawable.
- No production gateway or SMS credentials are included.
- The QA stack shares the production server and edge proxy, but its Compose project, database, Redis, media and private-document volumes are independent.
- Incoming call notifications are foreground-only until push infrastructure is configured.
- CI success does not replace two-device testing with real microphones, mobile carriers and TURN connectivity.


## باشگاه مشتریان، تخفیف و کیفیت متخصصان

### کد تخفیف و پرداخت
- در پنل مدیریت، بخش «باشگاه و کیفیت بازار» و زبانه «کدهای تخفیف» کد درصدی یا مبلغ ثابت ایجاد کنید.
- حداقل مبلغ سفارش، سقف تخفیف، تعداد استفاده و فعال/غیرفعال بودن کد کنترل می‌شود.
- مشتری کد را در صفحه پرداخت وارد می‌کند؛ مبلغ تخفیف از مبلغ نهایی پرداخت آزمایشی کم و پس از موفقیت پرداخت ثبت مصرف می‌شود.
- کدهای صادرشده از امتیاز باشگاه به همان مشتری محدودند و قابل انتقال نیستند.

### امتیاز و وفاداری مشتری
- امتیاز خرید پس از تکمیل سفارش و تسویه آزمایشی ثبت می‌شود؛ امتیاز پیش از تکمیل کار تعلق نمی‌گیرد.
- هر ۱۰۰٬۰۰۰ ریال مبلغ پرداخت‌شده، یک امتیاز پایه ایجاد می‌کند.
- سطح عضویت: برنزی، نقره‌ای، طلایی و پلاتینیوم.
- تبدیل ۵۰۰ امتیاز به کد تخفیف یک‌بارمصرف ۵۰٬۰۰۰ تومانی با اعتبار ۳۰ روز در اپ مشتری فعال است.
- اصلاح دستی امتیاز فقط توسط مدیر و همراه با علت و ثبت دفتر امتیاز انجام می‌شود.

### رتبه و انضباط متخصصان
- رتبه بر پایه امتیاز عملکرد و بازخوردهای ثبت‌شده: استاندارد، نقره‌ای، طلایی و الماسی.
- تخلف ابتدا در وضعیت «در انتظار بررسی» ثبت می‌شود؛ تا تصمیم مدیر، جریمه یا تعلیق اعمال نمی‌شود.
- درجه ۱: اخطار؛ درجه ۲: جریمه/اقدام اصلاحی؛ درجه ۳: تعلیق؛ درجه ۴: قطع همکاری.
- تکرار تخلف تأییدشده نیز می‌تواند به تعلیق (سه پرونده) یا قطع همکاری (پنج پرونده) منجر شود.
- متخصص می‌تواند تا هفت روز پس از ثبت تخلف تأییدشده اعتراض ثبت کند. اعتراض در صف بازبینی مدیر قرار می‌گیرد.
- جریمهٔ تأییدشده از سهم سفارش‌های بعدی متخصص کسر می‌شود، نه با برداشت پنهانی از موجودی قبلی کیف پول؛ اگر سهم یک سفارش کافی نباشد، مانده جریمه برای تسویه‌های بعدی باقی می‌ماند.
- پاداش متخصص ابتدا در صف تأیید قرار می‌گیرد؛ ثبت اعتبار کیف پول فقط در QA/محیط آزمایشی انجام می‌شود و به معنی پرداخت بانکی نیست.

### اعزام آنی نزدیک‌ترین متخصص
1. متخصص وضعیت دریافت سفارش را روشن و اجازه اشتراک موقعیت مکانی را فعال می‌کند.
2. اپ در زمان آنلاین بودن، موقعیت رضایت‌مندانه را هر یک دقیقه تازه می‌کند؛ رکورد مکانی پس از سه دقیقه بدون تازه‌سازی منقضی می‌شود.
3. مشتری هنگام ثبت درخواست فوری، موقعیت گوشی را با اجازه خود ارسال می‌کند.
4. فهرست متخصصان تأییدشده، آنلاین، واجد خدمت، بدون تعلیق و در شعاع حداکثر ۲۵ کیلومتر بر اساس فاصله و سپس امتیاز مرتب می‌شود.
5. مختصات دقیق مشتری به متخصصان فهرست یا صندوق ورودی آن‌ها نشان داده نمی‌شود؛ آدرس دقیق فقط در جریان مجاز سفارش تخصیص‌یافته قابل دسترسی است.
6. اگر متخصصی آنلاین نباشد، پیام نبود گزینه نزدیک نمایش داده می‌شود و درخواست همچنان در فهرست سفارش‌های مشتری باقی می‌ماند.

> در حال حاضر درگاه بانکی واقعی و تسویه بانکی فعال نیست. کد تخفیف، امتیاز و اعتبار کیف پول در محیط QA با پرداخت Sandbox آزموده می‌شوند.

# Forsat isolated QA sandbox

This is a disposable, local QA environment for testing Forsat end to end. It has its own PostgreSQL database, Redis instance, media storage and private onboarding storage. It does not mount, connect to, or import production data. Never enable the sandbox payment simulator on production or against a production database.

## Start the complete isolated stack

Requirements: Docker Engine and the Docker Compose v2 plugin.

From the repository root:

```bash
chmod +x scripts/qa-up.sh
./scripts/qa-up.sh
```

The local website is at `http://127.0.0.1:58180`, the admin panel at `http://127.0.0.1:58180/admin/`, and the API at `http://127.0.0.1:58100`. The script creates a private `.env.qa` file with random secrets on first run; do not commit or share it. The QA web container also joins the Docker `autoparts_proxy` network when that network exists, allowing the same isolated stack to be published through the existing edge proxy. The website and admin panel proxy only to the QA API service over the private Compose network; they never route to production. PostgreSQL is bound to `127.0.0.1:55433` and Redis to `127.0.0.1:56380`. All data is held in explicitly named `forsat_qa_*` volumes. No service is bound to a public network interface. This file is standalone: do not combine it with production or regular development Compose files.

## QA capabilities enabled

- Passwordless test login for non-admin customer/provider accounts (any valid E.164 mobile number).
- Wallet sandbox top-ups, deterministic simulated card success/failure, escrow holds, refunds before work starts, and provider ledger settlement.
- Mandatory sandbox checkout before starting/completing a paid order.
- In-app call signaling and WebRTC audio support.
- Persistent QA media and private provider-document storage.
- A separate QA admin bootstrap login at `qa-admin@forsat.local`; its random bootstrap password is stored in the private `.env.qa` file. On the shared server, the value is stored only in `/opt/forsat/.env.qa` with file permissions restricted to the deployment account. Retrieve it directly on the server when needed; never print it in public CI logs or commit it to the repository.

No SMS is sent: Kavenegar credentials are intentionally empty and OTP debug responses are disabled. Admin MFA is disabled only for this disposable local stack. Never reuse any local placeholder credentials outside QA.

## Initialize database and catalog

```bash
docker compose --env-file .env.qa -f docker-compose.qa.yml exec api alembic upgrade head
docker compose --env-file .env.qa -f docker-compose.qa.yml exec api python -m scripts.import_geo_units
docker compose --env-file .env.qa -f docker-compose.qa.yml exec api python -m scripts.seed_catalog
docker compose --env-file .env.qa -f docker-compose.qa.yml exec api python -m scripts.verify_catalog
```

To add clearly marked demo providers/services for discovery testing:

```bash
docker compose --env-file .env.qa -f docker-compose.qa.yml exec api python -m scripts.seed_demo
```

Demo providers/services are explicitly marked «نمونه». Do not seed fake customer accounts or fake orders; create those interactively using dev login and the real order flow.

## End-to-end test sequence

1. Create a customer account using an E.164 mobile number, e.g. `+989120000001`. No OTP is sent.
2. Create a separate provider account using a different number. Complete provider onboarding; use QA admin tools to review/approve identity documents; add an active service, set service areas and turn availability on.
3. As the customer, create marketplace, selected-provider, scheduled or immediate requests. Check required location/time validation.
4. As the provider, open incoming requests; accept an immediate/selected request or submit a quote for a marketplace request.
5. As the customer, compare quotes, accept one and verify the agreed price/order status.
6. Verify unpaid work cannot start. Add sandbox wallet balance or choose the simulated card gateway. Test insufficient balance and deterministic gateway failure, then success. No card details are collected and no money moves.
7. Verify successful checkout moves the amount into escrow. Repeat the same idempotency key and verify no duplicate top-up/charge.
8. Start the job as the assigned provider, complete it, and verify escrow is released to the provider wallet exactly once.
9. On a separate accepted but not started order, test refund and verify the customer's sandbox balance is restored and the order is cancelled. Refund after work starts must be rejected.
10. After a provider is assigned, initiate an in-app call from the order. The other participant receives an in-app ringing prompt while the app is foregrounded; accept/reject, exchange WebRTC offer/answer/ICE, mute and hang up.
11. Verify privacy: a third account cannot view another user's orders, wallet transactions, payment intents, call session or signaling payloads.
12. Exercise support case creation/replies/admin handling, provider portfolio uploads, service-area changes, document review, provider availability, and customer completion/review flows.

## Build and connect the mobile app

For public two-device testing, deploy this stack to `https://test.forsat.mobinatec.ir`. After the QA deployment succeeds, the **Forsat QA Android APK** workflow automatically builds an APK with `API_BASE_URL=https://test.forsat.mobinatec.ir` and stores it as the `Forsat-QA-Android-APK` artifact. The workflow rejects the production hostname and non-HTTPS URLs. Do not point a QA APK at production.

For a phone on the same computer/network, build with an API address reachable from that phone (not localhost on the phone):

```bash
flutter build apk --release --dart-define=API_BASE_URL=http://YOUR_COMPUTER_LAN_IP:58100
```

The default local QA website and API are loopback-only. For LAN device testing, deliberately change the API port binding to a private LAN interface and apply firewall rules. Never expose this sandbox directly to the public internet. For remote two-device testing, use a separate staging host, database, TLS ingress, restricted access and dedicated credentials.

## Call connectivity limitations

A public STUN server is a basic aid only. For reliable calls across restrictive mobile networks, provision TURN and pass short-lived credentials at build time:

```bash
--dart-define=TURN_SERVER_URL=turns:turn.example.net:5349
--dart-define=TURN_SERVER_USERNAME=<short-lived-username>
--dart-define=TURN_SERVER_CREDENTIAL=<short-lived-credential>
```

Do not bake long-lived TURN credentials into a public APK. Background/terminated-app ringing requires push delivery (e.g. FCM), Android notification channels/full-screen intent policy, and iOS PushKit/CallKit configuration.

## Stop and reset

Stop while preserving QA data:

```bash
docker compose --env-file .env.qa -f docker-compose.qa.yml down
```

Delete the QA stack and all QA database/media/private-document data for a clean run:

```bash
docker compose --env-file .env.qa -f docker-compose.qa.yml down -v
```

## Explicit non-goals

- Sandbox top-ups/gateway outcomes are fake ledger entries, not real deposits, card charges, refunds or bank settlement.
- Provider wallet balances are not withdrawable.
- No production gateway or SMS credentials are included.
- The public QA stack shares the production server and edge proxy, but uses its own Compose project, database, Redis, media and private-document volumes. It never uses the production database or production credentials.
- Incoming call notifications are foreground-only until push infrastructure is configured.
- CI success does not replace two-device testing with real microphones, mobile carriers and TURN connectivity.

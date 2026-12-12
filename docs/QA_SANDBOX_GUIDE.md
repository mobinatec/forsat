# Forsat isolated QA sandbox

This guide describes the non-production configuration for exercising the full order, wallet, payment, refund and call lifecycle. Never enable the sandbox payment simulator on the production environment or against a production database.

## Environment flags

Configure these only on a separate development/staging deployment with its own database:

```dotenv
ENVIRONMENT=staging
DEV_AUTH_ENABLED=true
PAYMENTS_SANDBOX_ENABLED=true
PAYMENTS_REQUIRE_CHECKOUT=true
```

All flags default safely. The payment API also checks the environment name; setting `PAYMENTS_SANDBOX_ENABLED=true` on `ENVIRONMENT=production` does not expose sandbox endpoints. Development login is likewise disabled in production.

Apply migrations before starting the API:

```bash
cd backend
alembic upgrade head
```

## End-to-end test sequence

1. Create a customer account using any E.164-formatted mobile number in the staging app. No OTP is sent.
2. Create a second account for a provider. Complete onboarding, approve the provider in admin, add an active service, set a service area and turn availability on.
3. As the customer, submit a marketplace, selected-provider, scheduled or immediate request.
4. As the provider, open incoming requests; accept an immediate/selected request or submit a quote to a marketplace request.
5. As the customer, compare quotes and accept one. The order becomes `accepted`.
6. Open Wallet and add test balance, or select the sandbox card gateway from the order payment action. The gateway can return a deterministic success or failure; no card number is collected and no money moves.
7. For wallet checkout, verify insufficient-balance handling, top up, and retry. For a successful payment, verify the amount is held in escrow.
8. Start the job as the assigned provider. Complete it and verify the escrow is released to the provider wallet exactly once.
9. Before starting work, test the refund action on an accepted order and verify the customer's sandbox balance is restored.
10. After a provider is assigned, initiate an in-app call from the order. The other participant receives an in-app ringing prompt while the app is open; accept/reject and exercise WebRTC audio, mute and hang-up.

## Call connectivity

The mobile client uses WebRTC audio and a signaling API. A public STUN server is configured as a basic connectivity aid. For reliable production calls across mobile carriers, NATs and restrictive networks, provision a TURN service and pass its values as build-time defines:

```bash
--dart-define=TURN_SERVER_URL=turns:turn.example.net:5349
--dart-define=TURN_SERVER_USERNAME=<short-lived-username>
--dart-define=TURN_SERVER_CREDENTIAL=<short-lived-credential>
```

Do not bake long-lived TURN credentials into a public APK. A production deployment should issue short-lived TURN credentials from an authenticated backend endpoint.

Incoming-call ringing currently polls while the app is foregrounded. Background/terminated-app ringing requires Firebase Cloud Messaging (or another push provider), Android notification channels/full-screen intent policy, and iOS PushKit/CallKit configuration. Those credentials and native platform configuration are not present in this repository yet.

## Explicit non-goals of this simulator

- Sandbox top-ups and gateway outcomes are fake ledger entries for QA only; they are not real deposits, card charges, refunds or bank settlement.
- Provider wallet balances are not withdrawable.
- No production payment gateway credentials are used.
- A successful CI build does not replace two-device network testing with real microphones, carriers and TURN connectivity.

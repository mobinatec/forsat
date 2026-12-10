# Production deployment

The production stack is intentionally separate from the development `docker-compose.yml`.
It uses the fixed Compose project `forsat-prod`, network `forsat_prod_network`, and
named volumes `forsat_prod_*`. It does not publish PostgreSQL or Redis ports and
binds the API only to `127.0.0.1:58000`; connect an existing host reverse proxy to
that loopback endpoint after configuring the domain/TLS independently.

## GitHub Actions secrets

Configure these repository Actions secrets (the workflow accepts the listed aliases):

| Purpose | Preferred secret | Accepted aliases |
|---|---|---|
| Server host | `SERVER_HOST` | `SSH_HOST`, `DEPLOY_HOST` |
| SSH user | `SERVER_USER` | `SSH_USER`, `DEPLOY_USER` |
| SSH private key | `SERVER_SSH_KEY` | `SSH_PRIVATE_KEY`, `DEPLOY_SSH_KEY` |
| SSH port (optional) | `SERVER_PORT` | `SSH_PORT`, defaults to 22 |
| PostgreSQL password | `POSTGRES_PASSWORD` | `DB_PASSWORD` |
| JWT signing secret | `JWT_SECRET_KEY` | — |
| OTP pepper | `OTP_PEPPER` | — |
| Kavenegar API key (recommended) | `KAVENEGAR_API_KEY` | — |
| Kavenegar OTP template (recommended) | `KAVENEGAR_OTP_TEMPLATE` | — |
| AI API key (optional) | `AI_API_KEY` | — |

Use a URL-safe random value (hex is suitable) for `POSTGRES_PASSWORD`, since it is
embedded in the SQLAlchemy connection URL. Use long, independently generated values
for `JWT_SECRET_KEY` and `OTP_PEPPER`. Secrets are written only to
`/opt/forsat/.env.production` on the host with mode 0600; they are never committed.

## Deployment behavior

A push to `main` deploys after the backend CI workflow succeeds. The workflow copies
the checked-out source to `/opt/forsat`, writes the protected environment file,
then runs only `docker compose -p forsat-prod -f docker-compose.production.yml up -d --build`.
It never runs `down -v`, global prune, or commands against other Compose projects.
Alembic migrations run on API startup. The idempotent public catalog seed runs after
the API becomes healthy.

The API health check is available on the host at `http://127.0.0.1:58000/health`.
The existing host reverse proxy should route the chosen domain to that address; this
deployment does not claim ports 80/443 or modify any shared proxy configuration.

## First deployment safety

Before first deployment, ensure `/opt/forsat` is reserved for this application and
that the host has Docker Engine with the Compose plugin, SSH access for the configured
user, and outbound access to GitHub Container/Python package registries as needed.
The deployment workflow creates the directory but does not inspect or alter other
applications. Database/media/Redis data persist in the three explicitly named
`forsat_prod_*` volumes.

# Production deployment operations

The production pipeline is driven by GitHub Actions:

1. Push changes to `main`.
2. `Backend CI` runs migrations and automated tests against an isolated CI database.
3. On successful completion, `Deploy Production` transfers the tested repository revision and protected environment to the production host over SSH.
4. Docker base images are transferred as a compressed archive over SCP and loaded separately from the SSH session.
5. Docker Compose deploys the isolated `forsat-prod` stack. API and web health checks must pass before the run succeeds.

## Safety boundaries

- Production secrets belong in the GitHub `production` environment, never in the repository.
- The production Compose project is `forsat-prod`; its persistent volumes are `forsat_prod_postgres_data`, `forsat_prod_redis_data`, and `forsat_prod_media_data`.
- Never use `docker compose down -v`, `docker volume rm`, or broad Docker prune commands as part of deployment.
- Keep the existing Codesazan and Auto Parts stacks, networks, volumes, and proxy configuration isolated.
- Public ingress and TLS are managed separately from the application containers bound to loopback ports `58000` and `58080`.

# ELDAHEHA self-hosted server

This deployment runs the static web client, FastAPI, the private Go media-ticket service, PostgreSQL, and Caddy HTTPS reverse proxy on one VPS.
The database, API, web, and Go media-ticket service are private to the Docker network; only Caddy publishes ports 80 and 443.

## Requirements

- A Linux VPS (Ubuntu 24.04 LTS recommended), with a public IPv4 address.
- A domain or subdomain whose DNS A record points to the VPS.
- Docker Engine and the Docker Compose plugin.
- At least 2 GB RAM for a small test deployment; size up for real traffic and media workloads.

## Prepare the VPS

Install Docker Engine using Docker's official Ubuntu instructions. Create a non-root deployment user, keep SSH key authentication enabled, and apply operating-system security updates.

Configure the provider firewall to allow inbound TCP 22 (preferably restricted to your own IP), TCP 80, and TCP 443. Do not open 5432 or 8000 to the public internet.

Clone this repository on the VPS, then:

```sh
cp deploy/.env.example deploy/.env
```

Edit `deploy/.env` and set:
- `DOMAIN`: the DNS name pointing to this VPS.
- `POSTGRES_PASSWORD`: a unique long random password.
- `JWT_SECRET_KEY`: a unique random secret with at least 32 bytes.
- `DATA_ENCRYPTION_KEY_B64`: Base64 encoding of a cryptographically random 32-byte key.

Generate values on the VPS with a trusted cryptographic random generator. Keep `deploy/.env` private, restrict its permissions (for example `chmod 600 deploy/.env`), and never commit it.

## Start

From the repository root:

```sh
docker compose --env-file deploy/.env -f deploy/docker-compose.yml build
docker compose --env-file deploy/.env -f deploy/docker-compose.yml run --rm api alembic upgrade head
docker compose --env-file deploy/.env -f deploy/docker-compose.yml up -d
docker compose --env-file deploy/.env -f deploy/docker-compose.yml ps
```

Caddy obtains and renews HTTPS certificates automatically after DNS is correct and ports 80/443 are reachable.

Check:
- `https://YOUR_DOMAIN/health`
- API documentation is disabled in production by default.

## Operations

View logs:

```sh
docker compose --env-file deploy/.env -f deploy/docker-compose.yml logs -f api media db web caddy
```

Create a database backup:

```sh
chmod +x deploy/backup.sh
POSTGRES_PASSWORD is loaded by Compose from deploy/.env
./deploy/backup.sh
```

Copy backups off the VPS to a separate protected location and periodically test restoration. A backup stored only on the same VPS does not protect against disk or server loss.

Update after reviewing changes:

```sh
git pull
docker compose --env-file deploy/.env -f deploy/docker-compose.yml build api media web
docker compose --env-file deploy/.env -f deploy/docker-compose.yml run --rm api alembic upgrade head
docker compose --env-file deploy/.env -f deploy/docker-compose.yml up -d
```

## Important production gaps

This is a self-hosting foundation, not a claim that the platform is production-audited. Before public launch, add tested off-server automated backups, monitoring and alerting, SSH hardening, OS patch automation, API rate limiting, email verification and password recovery, admin provisioning, payment-provider integration, and a documented incident/recovery process. Video files should use dedicated object/media storage; do not store video binaries in PostgreSQL.

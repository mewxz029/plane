# Local Testing: Authentik OIDC SSO

How to test the OIDC integration locally with a self-hosted Authentik instance.

## Quick path (recommended): one-command dev stack

```bash
docker compose -f docker-compose-oidc-dev.yml up --build
```

Everything is bootstrapped automatically — Plane infra (tmpfs, disposable), Plane API with the OIDC-only flag set, Authentik with a blueprint-provisioned OAuth2 provider, and admin users on both sides:

| What           | URL                                      | Credentials                             |
| -------------- | ---------------------------------------- | --------------------------------------- |
| Plane API      | http://localhost:8000                    | —                                       |
| Authentik      | http://localhost:9000                    | `akadmin` / `admin-local-dev`           |
| Plane god-mode | http://localhost:3001 (needs `pnpm dev`) | `admin@plane.local` / `admin-local-dev` |

Test the login: run `pnpm dev` for the web UI (localhost:3000) and click **Continue with Authentik**, or hit `http://localhost:8000/auth/oidc/` directly. Log in as `akadmin` / `admin-local-dev` — you land back in Plane with an auto-provisioned user.

Tear down completely: `docker compose -f docker-compose-oidc-dev.yml down -v`

Dev-stack files: `docker-compose-oidc-dev.yml`, `dev/oidc/authentik-blueprint.yaml` (provider with fixed client id/secret + dev-only `email_verified: true` scope mapping), `dev/oidc/bootstrap_plane.py` (instance + admin bootstrap).

Notes learned building this (verified against Authentik 2026.5):

- Authentik requires explicit `grant_types: [authorization_code]` on the provider — an empty list rejects authorize requests as "malformed".
- Authentik's built-in `email` scope mapping hardcodes `email_verified: False`; Plane's strict fail-closed check rejects that login (`OAUTH_PROVIDER_UNVERIFIED_EMAIL`). The blueprint ships a dev-only mapping asserting `true`; in production, verify emails in Authentik and map the real state.
- Split-horizon URLs work out of the box: `OIDC_URL_AUTHORIZE` is browser-facing (`localhost:9000`), `OIDC_URL_TOKEN`/`OIDC_URL_USERINFO` are container-facing (`authentik-server:9000`) — possible precisely because the three endpoints are separate config keys with no discovery fetch.

## Manual path (own Authentik, local venv)

## Prerequisites

- Docker + Docker Compose
- Node.js + pnpm (for web/admin)
- Python 3.12+ with `uv` or `pip` (for API server)

## 1. Start Plane infrastructure

```bash
docker compose up plane-db plane-redis plane-mq plane-minio -d
```

## 2. Start the Plane API server

```bash
cd apps/api
python manage.py migrate
python manage.py runserver 8000
```

## 3. Start the Plane web + admin (optional, for full UI)

```bash
pnpm dev  # web:3000, admin:3001
```

## 4. Start Authentik

```bash
mkdir -p ~/authentik && cd ~/authentik
curl -s https://goauthentik.io/docker-compose.yml -o docker-compose.yml
curl -s https://goauthentik.io/.env -o .env

# Set admin password
sed -i '' 's/.*=.*/AK_ADMIN_PASSWORD=adminpass123/' .env  # macOS
# sed -i 's/.*=.*/AK_ADMIN_PASSWORD=adminpass123/' .env  # Linux

docker compose up -d
# Authentik UI: http://localhost:9000 (akadmin / adminpass123)
```

## 5. Configure Authentik

1. Open `http://localhost:9000`, log in as `akadmin`
2. Create an **Application** → name: `plane`
3. Create an **OAuth2/OpenID Provider**:
   - Client type: **Confidential**
   - Redirect URIs:
     ```
     http://localhost:8000/auth/oidc/callback/
     http://localhost:8000/auth/spaces/oidc/callback/
     ```
   - Scopes: `openid`, `email`, `profile`
4. Copy the **Client ID** + **Client Secret**
5. Find the endpoint URLs in `.well-known/openid-configuration`:
   ```
   http://localhost:9000/application/o/<app-slug>/.well-known/openid-configuration
   ```
   You need three URLs from the response:
   - `authorization_endpoint`
   - `token_endpoint`
   - `userinfo_endpoint`

## 6. Configure Plane

### Option A: Admin UI (recommended)

1. Open `http://localhost:3001` (god-mode admin)
2. Go to **Authentication → OIDC → Configure**
3. Paste the 3 endpoint URLs + Client ID + Client Secret
4. Set Display Name to `Authentik`
5. Enable the OIDC toggle
6. Disable Magic Link + Password login (OIDC-only mode)

### Option B: Environment variables

Set these in `apps/api/.env` before starting the API server:

```env
IS_OIDC_ENABLED=1
OIDC_DISPLAY_NAME=Authentik
OIDC_URL_AUTHORIZE=http://localhost:9000/application/o/authorize/
OIDC_URL_TOKEN=http://localhost:9000/application/o/token/
OIDC_URL_USERINFO=http://localhost:9000/application/o/userinfo/
OIDC_CLIENT_ID=<paste-from-authentik>
OIDC_CLIENT_SECRET=<paste-from-authentik>
ENABLE_MAGIC_LINK_LOGIN=0
ENABLE_EMAIL_PASSWORD=0
ENABLE_SIGNUP=1
```

## 7. Test

1. Open `http://localhost:8000` (Plane app) or `http://localhost:3000` (web UI)
2. Click **"Continue with Authentik"**
3. Authentik login page appears
4. Log in with Authentik credentials
5. Redirects back to Plane — user auto-created/linked by email

## Troubleshooting

- **"OIDC_NOT_CONFIGURED"** → check that all 5 config keys are set (3 URLs + client ID + secret)
- **"OAUTH_PROVIDER_UNVERIFIED_EMAIL"** → Authentik default mappings send `email_verified: true`; if using a different IdP, ensure the userinfo endpoint returns `email_verified: true` (boolean, not string)
- **Double login after sign-out** → expected SSO behavior; Authentik session persists. End the Authentik session separately or use RP-initiated logout (not implemented)
- **Port conflicts** → Authentik uses 9000/9443, Plane uses 8000/3000/3001. Adjust if needed

## Deprovisioning test

1. Disable a user in Authentik
2. The user's Plane session remains active (up to 7 days / `SESSION_COOKIE_AGE`)
3. To immediately block: deactivate the user in Plane god-mode too

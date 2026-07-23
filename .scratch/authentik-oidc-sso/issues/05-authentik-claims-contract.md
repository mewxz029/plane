# 05 — Authentik provider & claims contract

Type: grilling
Status: resolved
Blocked by: 03

## Question

Pin the Authentik-side configuration and the claims contract Plane consumes: application/provider type in Authentik, client type (confidential), redirect URIs (web/space/admin as applicable), scopes (openid, profile, email — offline_access?), signing algorithm, and exactly which claims map to Plane user fields (email, display name, avatar). Also: discovery endpoint URL shape for a self-hosted Authentik instance.

## Answer

(Decided with user, 2026-07-20.)

**Plane-side config keys** (seeded via `instance_config_variables`, env-var fallback automatic):

- `OIDC_URL_AUTHORIZE`, `OIDC_URL_TOKEN`, `OIDC_URL_USERINFO` — **three explicit URL keys, no discovery fetch**. Dumbest code, zero runtime HTTP, matches `gitea.py` static-URL pattern. (Refines ticket 03's "discovery URL" gist — discovery document is used by the _human_ to find these URLs, never fetched by Plane.)
- `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` (encrypted), `IS_OIDC_ENABLED`.
- `OIDC_DISPLAY_NAME` — login button reads "Continue with <name>" (e.g. Authentik); fallback "Continue with OIDC". Mirrors `github_app_name` exposure in `/api/instances/`.

**Scopes**: `openid email profile` — **no `offline_access`**; refresh tokens add nothing (Django session carries auth after callback). Session-lifetime ticket may revisit.

**Claims contract** (userinfo endpoint, bearer token — fits `OauthAdapter.get_user_response()`):

- `sub` → `provider_id` (Account key)
- `email` → user email (linking key)
- `email_verified` — **strict fail-closed**: must be `true` or login rejected with `OAUTH_PROVIDER_UNVERIFIED_EMAIL` (mirrors `google.py`; GHSA-7j95-vh8g-f365). No escape-hatch flag. This is the account-takeover boundary since linking is by email.
- `given_name`/`family_name` → first/last name; `picture` → avatar.

**Authentik-side setup**:

- Application + **OAuth2/OpenID Provider**, confidential client, authorization-code flow.
- Redirect URIs (strict): `https://<plane-host>/auth/oidc/callback/` and `https://<plane-host>/auth/spaces/oidc/callback/`.
- Scopes granted: openid, email, profile (default property mappings send `email_verified: true`).
- Signing key RS256 (default) — irrelevant to Plane: CE never validates the id_token JWT; token exchange is server-to-server.
- Endpoint URLs for the three config keys come from `https://<authentik-host>/application/o/<app-slug>/.well-known/openid-configuration` (read by the human during setup).

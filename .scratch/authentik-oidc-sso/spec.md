# Spec: Generic OIDC SSO (Authentik) for Plane CE

Hand-off implementation spec. Produced by the wayfinder effort in [map.md](map.md); every decision below links its ticket. Repo: this Plane CE fork, base branch `preview`. Full codebase research: [research/ce-auth-extension-points.md](research/ce-auth-extension-points.md); proxy-approach rejection evidence: [research/proxy-approach-viability.md](research/proxy-approach-viability.md).

## Goal

Self-hosted Authentik becomes the **sole** login path for workspace users via a new in-fork **generic OIDC** OAuth provider. Instance-admin (god-mode) email/password login stays as break-glass. First OIDC login auto-creates/links users by verified email. Fork divergence kept minimal for upstream merges.

## Approach (decided)

In-fork generic OIDC provider, written fresh against today's codebase, modeled on the Gitea provider; upstream PR [makeplane/plane#3341](https://github.com/makeplane/plane/pull/3341) is a design reference only. Proxy/forward-auth ruled out — Plane consumes no identity headers; forward auth yields double login and breaks API keys, live-server websockets, and public space links. ([Decide approach](issues/03-decide-approach.md), [Proxy viability](issues/02-proxy-approach-viability.md))

## Configuration contract (decided)

New `InstanceConfiguration` keys (DB rows with env-var fallback via `get_configuration_value`; seed in `apps/api/plane/utils/instance_config_variables/core.py`, aggregate list included):

| Key                  | Notes                                                                                                                                                  |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `OIDC_URL_AUTHORIZE` | Explicit URL — **no discovery fetch at runtime**; human reads `https://<authentik>/application/o/<slug>/.well-known/openid-configuration` during setup |
| `OIDC_URL_TOKEN`     | same                                                                                                                                                   |
| `OIDC_URL_USERINFO`  | same                                                                                                                                                   |
| `OIDC_CLIENT_ID`     |                                                                                                                                                        |
| `OIDC_CLIENT_SECRET` | `is_encrypted: True`                                                                                                                                   |
| `IS_OIDC_ENABLED`    | seed default `"0"` (gitea pattern — avoids touching `configure_instance.py`)                                                                           |
| `OIDC_DISPLAY_NAME`  | login button "Continue with <name>", fallback "Continue with OIDC"; exposed in `/api/instances/` like `github_app_name`                                |

Scopes: `openid email profile` — **no `offline_access`** (Django session carries auth; refresh tokens unused). ([Authentik provider & claims contract](issues/05-authentik-claims-contract.md))

### Claims mapping (userinfo endpoint, bearer token)

- `sub` → `provider_id` (`Account` key `(user, provider="oidc", provider_account_id)`)
- `email` → linking key
- `email_verified` — **strict fail-closed**: not `true` ⇒ reject with `OAUTH_PROVIDER_UNVERIFIED_EMAIL` (mirrors `google.py`; GHSA-7j95-vh8g-f365). No escape hatch. This is the account-takeover boundary since linking is by email.
- `given_name`/`family_name` → first/last name; `picture` → avatar.

## Change list (from [research](research/ce-auth-extension-points.md) §8 — file-by-file detail there)

**New files (~10):**

| File                                                                         | Copy from                                                                   |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `apps/api/plane/authentication/provider/oauth/oidc.py`                       | `gitea.py` (URL/host handling) + `google.py` (`email_verified` fail-closed) |
| `apps/api/plane/authentication/views/app/oidc.py`                            | `views/app/gitlab.py`                                                       |
| `apps/api/plane/authentication/views/space/oidc.py`                          | `views/space/gitlab.py`                                                     |
| `apps/admin/components/authentication/oidc-config.tsx`                       | `gitlab-config.tsx`                                                         |
| `apps/admin/app/(all)/(dashboard)/authentication/oidc/page.tsx` + `form.tsx` | `gitlab/` pair                                                              |
| OIDC/Authentik logo SVG × 3                                                  | `apps/admin`, `apps/web`, `apps/space` asset dirs                           |

**Edited files (~13, all append-only):** `authentication/urls.py` (+4 routes: `oidc/`, `oidc/callback/`, `spaces/oidc/`, `spaces/oidc/callback/`), `views/__init__.py`, `adapter/error.py` (+`OIDC_NOT_CONFIGURED`, `OIDC_OAUTH_PROVIDER_ERROR` — pick numbers clear of upstream tail), `adapter/oauth.py` (+elif in `authentication_error_code()`), `adapter/base.py` (+`"oidc": "ENABLE_OIDC_SYNC"` dict entry, optional), `instance_config_variables/core.py`, `license/api/views/instance.py` (+`is_oidc_enabled`, `oidc_display_name`), `packages/types/src/instance/auth.ts` + `base.ts`, `packages/constants/src/auth/index.ts` (mirror error numbers), `apps/admin/hooks/oauth/core.tsx` + `index.ts`, `apps/web/core/hooks/oauth/core.tsx`, `apps/space/hooks/oauth/core.tsx` (+ optional error-string helpers).

**Untouched:** signout flow, session/middleware/rate-limit, `complete_login_or_signup()` provisioning logic, credentials providers, `configuration.py` admin PATCH endpoint, `canDisableAuthMethod`.

## OIDC-only enforcement (decided — config, zero code)

Deployment flag set: `ENABLE_MAGIC_LINK_LOGIN=0`, `ENABLE_EMAIL_PASSWORD=0` (both enforced server-side), google/github/gitlab/gitea left unconfigured, `IS_OIDC_ENABLED=1`, `ENABLE_SIGNUP=1` (safe: the only remaining signup path is the OIDC callback). Break-glass verified: god-mode sign-in (`plane/license/api/views/admin.py:269`) never checks `ENABLE_EMAIL_PASSWORD`. Accepted: a god-mode admin can re-enable methods in the UI. ([Enforcing OIDC-only login](issues/04-enforce-oidc-only.md))

## Provisioning & linking (decided — existing behavior, documented)

Auto-create on first login via `Adapter.complete_login_or_signup()` (`adapter/base.py:309`): link purely by email; new users get random password, `is_password_autoset=True`. Silent linking of pre-existing (magic-link-era) accounts accepted — trust anchor is strict `email_verified`. Deactivated (`USER_ACCOUNT_DEACTIVATED`, `base.py:326`) and bot accounts blocked as today. ([Existing-user linking & edge cases](issues/08-existing-user-linking-edge-cases.md))

## Logout & sessions (decided — existing behavior, documented)

Plane-only sign-out; no RP-initiated logout, no `OIDC_URL_ENDSESSION`. Independent lifetimes: Plane session 7 days (`SESSION_COOKIE_AGE`, env-tunable). ([Logout & session lifetimes](issues/07-logout-and-session-lifetimes.md))

## Authentik setup (operator steps)

1. Create Application + **OAuth2/OpenID Provider**: confidential client, authorization-code flow, signing key RS256 (default — Plane never validates the id_token; exchange is server-to-server).
2. Redirect URIs (strict): `https://<plane-host>/auth/oidc/callback/` and `https://<plane-host>/auth/spaces/oidc/callback/`.
3. Scopes: openid, email, profile (default mappings send `email_verified: true`).
4. Read `.well-known/openid-configuration` for the three endpoint URLs; enter them + client id/secret in Plane god-mode → Authentication → OIDC (or ship as env vars).

## Runbooks

- **Deprovision a user**: disable in Authentik **and** deactivate in Plane — a live Plane session survives up to `SESSION_COOKIE_AGE` (7d default) otherwise. Optionally lower `SESSION_COOKIE_AGE`.
- **Change a user's email**: update in Plane at the same time as (or before) Authentik — otherwise next login auto-creates a duplicate user (linking is by email, `sub` not consulted).
- **IdP outage / lockout**: god-mode email/password login unaffected; admin can temporarily re-enable magic link if needed.

## Fork-maintenance watch items

1. Error-code **numbers** must stay in sync forever between `adapter/error.py` and `packages/constants/src/auth/index.ts`; collisions with future upstream codes are the real hazard.
2. `license/api/views/instance.py` positional tuple unpack — most conflict-prone edit on upstream merges (mechanical to resolve).
3. Upstream security sweeps patch all sibling provider files (e.g. GHSA email-verification hardening) and won't know about `oidc.py` — mirror manually on each merge.

## Out of scope (per map)

Plane EE purchase; Authentik group → Plane role mapping; mobile/API-token auth flows; the implementation itself (this spec is the hand-off).

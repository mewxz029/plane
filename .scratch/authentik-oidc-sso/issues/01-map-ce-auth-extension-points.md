# 01 — Map Plane CE auth extension points for a new OIDC provider

Type: research
Status: resolved

## Question

What exactly must change in this repo to add a new generic OIDC provider (Authentik) alongside the existing OAuth providers? Map every touch point:

- Provider/adapter layer: `apps/api/plane/authentication/adapter/` (base.py, oauth.py) and `provider/oauth/` — what a new provider class implements; how gitlab.py/google.py differ from github.py.
- URL/view wiring: `apps/api/plane/authentication/urls.py` and `views/` — endpoints per provider (initiate + callback, web vs space variants).
- Instance configuration: how `IS_GOOGLE_ENABLED`-style keys are defined, stored, and served (search `plane/license` / instance configuration models); what new keys an OIDC provider needs (client id/secret, discovery URL, etc.).
- Admin app: how `apps/admin` exposes provider config forms/toggles (see `apps/admin/components/authentication/`).
- Web login page: how `apps/web` (and `apps/space`) decide which login buttons to show.
- User provisioning path: where OAuth callback creates/links users by email today (must support auto-create).

Deliver: findings file at `.scratch/authentik-oidc-sso/research/ce-auth-extension-points.md` — the touch-point list with file paths, an estimate of change surface (files touched, new vs edited), and an upstream-merge-risk note per touch point.

## Answer

No plugin registry — providers are copy-paste wired at ~10 fixed touch points. Change surface: **~10 new files** (backend `provider/oauth/oidc.py` + app/space view modules, admin config component + page/form pair, 3 logo assets) and **~13 edited files**, every edit an append-only addition to an enumeration (urls.py routes, views `__init__`, error-code dict, `instance_config_variables/core.py`, `license/api/views/instance.py`, TS type unions, admin auth-mode map, web+space oauth hooks, constants error enum).

Contrary to the hypothesis, **gitea.py — not gitlab.py — is the closest generic-OIDC template**: configurable host with scheme validation and OIDC-style scopes; gitlab.py is second. A new provider class implements only `__init__` (config via `get_configuration_value`), `set_token_data`, and `set_user_data` (must fail closed on unverified email — linking is purely by email in `Adapter.complete_login_or_signup()`, base.py:309, which already auto-provisions users gated by `ENABLE_SIGNUP`). Magic-link/password kill switches already exist (`ENABLE_MAGIC_LINK_LOGIN`, `ENABLE_EMAIL_PASSWORD`), enforced server-side.

Merge risk: low overall (same diff shape as upstream's own Gitea addition). Watch items: backend/frontend error-code number sync, the positional tuple unpack in `instance.py`, and manually mirroring future upstream security sweeps across provider files (upstream won't know about `oidc.py`).

Full findings: [research/ce-auth-extension-points.md](../research/ce-auth-extension-points.md)

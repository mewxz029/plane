# Proxy / forward-auth approach viability for OIDC-only login on Plane CE

Ticket: `.scratch/authentik-oidc-sso/issues/02-proxy-approach-viability.md`
Date: 2026-07-20

## 1. Does Plane CE support any header / remote-user auth? — No (verified in-repo)

Checked `apps/api/plane/authentication/` and `apps/api/plane/settings/common.py` on branch `preview`:

- Auth providers in CE are exactly: `credentials/email.py`, `credentials/magic_code.py`, and OAuth adapters `oauth/{google,github,gitlab,gitea}.py`. There is no OIDC provider and no header-based provider.
- `AUTHENTICATION_BACKENDS = ("django.contrib.auth.backends.ModelBackend",)` — no `RemoteUserBackend`.
- `MIDDLEWARE` contains Plane's own `plane.authentication.middleware.session.SessionMiddleware` plus standard Django auth middleware — no `RemoteUserMiddleware`, no code anywhere consuming `REMOTE_USER` or `X-authentik-*` / `X-Forwarded-User` headers (grep for `REMOTE_USER|RemoteUser|HTTP_X_` matches only `SECURE_PROXY_SSL_HEADER` in `settings/production.py`).
- Sessions are Plane's own DB-backed session cookies; login state is created **only** by Plane's own flows (password, magic code, or one of the four hardcoded OAuth adapters).

Consequence: no proxy can hand Plane an identity. A forward-auth layer can _gate_ HTTP access, but Plane will still present its own login page and mint its own session.

## 2. Prior art

### Upstream position: OIDC is deliberately paid

- **[Issue #413 — "[FR] Support OIDC"](https://github.com/makeplane/plane/issues/413)** (Mar 2023): the original request, explicitly naming Authentik/Keycloak. **Closed as not planned.**
- **[PR #3341 — OpenID Connect for self-hosted instances](https://github.com/makeplane/plane/pull/3341)** (Torben Raab, Jan 2024): a complete OIDC implementation — Django provider adapter pattern, issuer-URL discovery, end-session logout, God-Mode config UI, tested against **Authentik** and Keycloak. **Closed unmerged**; maintainers said SSO would be a paid enterprise feature; thread locked as "too heated" (Apr 2024).
- **[Issue #8047 — "Move OIDC back to self-hosted OSS (Plane Free)"](https://github.com/makeplane/plane/issues/8047)** (Oct 2025): OIDC existed in v1 free self-hosted, moved behind a ~$8/seat paywall in v2. Still open, no maintainer commitment.
- **[Official docs — OIDC SSO](https://developers.plane.so/self-hosting/govern/oidc-sso)**: labeled **Pro/Business only**; configured at `/god-mode/authentication/oidc` with Client ID/Secret, Authorize/Token/UserInfo URLs, callback `/auth/oidc/callback/`. Not available in CE.

### Community forks (the in-fork alternative's prior art)

- **[torbenraab/plane](https://github.com/torbenraab/plane)** — the PR #3341 author's maintained fork ("SSO Tax" workaround). Last release v0.23.1 (Oct 2024); **archived read-only Apr 14, 2025** — author lacked time and his company phased it out because "we had to maintain a fork". Best-quality reference implementation, but dead.
- **[bitbay/plane-oidc](https://github.com/bitbay/plane-oidc)** — fork packaging the same PR #3341 work; last push **Jan 23, 2024**. Stale.
- No community reports found of anyone successfully running Plane behind Authentik forward auth / oauth2-proxy as an SSO substitute (targeted search returned nothing) — consistent with it not actually working for login.

Takeaway: everyone who wanted OIDC-only on CE ended up patching the Django auth app (in-fork provider adapter), not proxying. Both public forks are now unmaintained, but PR #3341's diff remains the strongest blueprint: it plugs into exactly the `adapter/oauth.py` + `provider/oauth/*` + `views/` structure that still exists in current CE.

## 3. Authentik-side options

- **OAuth2/OpenID provider** ([docs](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/)): standard OIDC IdP. Requires the _app_ to speak OIDC — Plane CE cannot (see §1) unless forked. This is the mode the in-fork alternative and Plane's paid OIDC both use.
- **Proxy provider / forward auth** ([docs](https://docs.goauthentik.io/add-secure-apps/providers/proxy/)): outpost (or your nginx/Traefik/Caddy via forward-auth subrequest) authenticates the browser and injects `X-authentik-username`, `X-authentik-email`, `X-authentik-uid`, `X-authentik-groups`, etc. The docs are explicit that the downstream app must be configured to **trust and consume these headers**; apps with their own session/login systems are the poor fit case. Plane consumes none of them, so the headers are dropped on the floor.

## 4. Failure modes of putting Plane behind forward auth

1. **Double login (guaranteed, not incidental)**: Authentik authenticates the browser, then Plane still shows its own login page and requires email+magic-code/password or one of its four OAuth buttons. Forward auth adds a gate; it does not create a Plane session. "OIDC-only" is unachievable — Plane's native credentials remain the real login, so you also don't get centralized deprovisioning (a user disabled in Authentik still has a valid Plane session/password unless separately removed).
2. **Non-browser clients break**: Plane's REST API (`/api/v1/…` with `X-API-Key`), inbound integration callbacks, and the mobile app cannot follow interactive OIDC redirects. You'd need proxy bypass rules ("unauthenticated paths") for those routes — and every bypass re-exposes Plane's native auth endpoints, further defeating OIDC-only and creating a security-configuration minefield.
3. **Live server / websockets**: the collaborative editor (`/live`, Hocuspocus websockets) must pass through the auth layer; Authentik's proxy supports websockets but forward-auth subrequest setups on nginx/Traefik need explicit upgrade-header handling, and any auth-redirect on a WS upgrade fails silently (broken pages docs/live editing).
4. **Space/public routes**: Plane's public "space" app (published views/pages) is meant to be anonymous; blanket forward auth breaks link-sharing unless carved out.
5. **Session lifetime mismatch**: two independent sessions (Authentik cookie + Plane cookie) expire on different clocks — logout from Authentik does not log out Plane, and vice versa.

## Verdict: **not-viable**

A proxy / forward-auth layer cannot deliver OIDC-only login to Plane CE with zero/near-zero code changes. Plane CE has no header/remote-user ingestion point at all, so the best a proxy can do is add a second, redundant login wall in front of Plane's own — while breaking API keys, webhooks/integrations, public spaces, and complicating websockets. Forward auth is only sensible as an _additional_ perimeter, never as the SSO mechanism itself.

The realistic path is the **in-fork OIDC provider**: add an OIDC adapter next to `apps/api/plane/authentication/adapter/oauth.py` and `provider/oauth/{google,github,…}.py`, mirroring the existing OAuth provider pattern. Strongest prior-art references for that:

1. **[makeplane/plane PR #3341](https://github.com/makeplane/plane/pull/3341)** — complete, Authentik-tested OIDC implementation against the same auth architecture; the canonical diff to adapt.
2. **[torbenraab/plane](https://github.com/torbenraab/plane)** (archived Apr 2025, releases through v0.23.1) — that PR maintained as a running fork for ~1.5 years; shows the rebase burden and what upkeep looks like.
3. **[bitbay/plane-oidc](https://github.com/bitbay/plane-oidc)** — secondary packaging of the same work; plus **[issue #8047](https://github.com/makeplane/plane/issues/8047)** / **[official OIDC docs](https://developers.plane.so/self-hosting/govern/oidc-sso)** confirming upstream keeps OIDC paid (Pro/Business), so no upstream CE solution is coming.

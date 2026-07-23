# Map: Authentik OIDC SSO for Plane CE (label: wayfinder:map)

**STATUS: COMPLETE (2026-07-20)** — destination reached; hand-off spec at [spec.md](spec.md). No open tickets.

## Destination

A locked approach decision (in-fork OIDC provider vs proxy workaround) plus a complete hand-off spec (`spec.md` in this directory) for making self-hosted Authentik the **sole** login path for workspace users in this Plane CE fork. Implementation itself is beyond this map.

## Notes

- Repo: Plane CE fork, branch base `preview`. Auth lives in `apps/api/plane/authentication/` (adapter base `adapter/oauth.py`; providers google/github/gitlab/gitea in `provider/oauth/`). No OIDC provider exists in CE; Plane ships OIDC only in paid tiers.
- Standing constraints (from charting grill, 2026-07-20):
  - **EE/Pro purchase is off the table** — must stay CE.
  - **OIDC only** for workspace users: magic link, password, other OAuth disabled.
  - **Instance admin (god-mode) keeps email/password** as break-glass — not behind Authentik.
  - **Auto-provision**: first Authentik login creates the Plane user, matched/linked by email.
  - **Track upstream**: changes minimal and isolated so upstream merges stay easy.
- Skills to consult per ticket: `/research` (research), `/grilling` + `/domain-modeling` (grilling).
- Research assets live in `.scratch/authentik-oidc-sso/research/`, linked from tickets.

## Decisions so far

<!-- one line per closed ticket: gist + link -->

- [Map Plane CE auth extension points](issues/01-map-ce-auth-extension-points.md) — **Small, idiomatic change**: ~10 new files + ~13 append-only edits, shaped like upstream's own Gitea provider addition. `gitea.py` is the template (configurable host, `openid email profile`); auto-provision-by-email already exists in `adapter/base.py:309` gated by `ENABLE_SIGNUP`; `ENABLE_MAGIC_LINK_LOGIN`/`ENABLE_EMAIL_PASSWORD` kill switches already exist server-side. Merge risk low; watch error-code sync, `instance.py` tuple unpack, upstream security sweeps missing `oidc.py`.
- [Proxy / forward-auth approach viability](issues/02-proxy-approach-viability.md) — **Not viable.** Plane CE consumes no identity headers (`ModelBackend` only); forward auth ⇒ guaranteed double login, breaks API keys/websockets/public links. Prior art (upstream PR #3341, torbenraab fork) all patches the Django auth app in-fork instead.
- [Decide approach: in-fork OIDC provider vs proxy](issues/03-decide-approach.md) — **In-fork generic OIDC provider, written fresh** against today's codebase, modeled on `gitea.py`; PR #3341 as design reference only. Config = discovery URL + client id/secret.
- [Enforcing OIDC-only login](issues/04-enforce-oidc-only.md) — **Config-only, zero enforcement code**: `ENABLE_MAGIC_LINK_LOGIN=0`, `ENABLE_EMAIL_PASSWORD=0`, other OAuth unconfigured, `ENABLE_SIGNUP=1` (only signup path left is OIDC callback). God-mode admin sign-in is a separate path — break-glass intact. Accepted: admin could re-flip flags in UI.
- [Authentik provider & claims contract](issues/05-authentik-claims-contract.md) — **3 explicit endpoint URL keys (no discovery fetch)** + client id/secret + `OIDC_DISPLAY_NAME`; scopes `openid email profile` (no offline_access); `email_verified` strict fail-closed; standard claims map; Authentik = confidential OAuth2/OpenID provider, redirect URIs `/auth/oidc/callback/` + `/auth/spaces/oidc/callback/`.
- [Logout & session lifetimes](issues/07-logout-and-session-lifetimes.md) — **Plane-only sign-out, no RP-initiated logout; independent lifetimes accepted** (7-day `SESSION_COOKIE_AGE`, env-tunable). Deprovisioning runbook: disable in Plane too, or shorten session age.
- [Existing-user linking & edge cases](issues/08-existing-user-linking-edge-cases.md) — **Silent link by verified email accepted; email changes handled by runbook** (update Plane before/with Authentik, else duplicate user); deactivated/bot guards already in code, kept as-is. Zero code.
- [Assemble the hand-off spec](issues/06-assemble-handoff-spec.md) — **[spec.md](spec.md) written**; folds all decisions, change list, Authentik setup, runbooks, watch items. Closes the map.

## Not yet specified

(empty — all former fog is decided or absorbed: deployment wiring is covered by [Assemble the hand-off spec](issues/06-assemble-handoff-spec.md), whose question includes instance-config/env wiring; the full key list is now fixed by the enforcement and claims tickets.)

## Out of scope

- Buying Plane EE/Pro — ruled out during charting.
- Authentik group → Plane workspace/project role mapping — authentication only; roles stay managed in Plane.
- The implementation itself — this map ends at the hand-off spec.
- Mobile app / API-token auth flows — untouched by this effort.

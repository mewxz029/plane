# 03 — Decide approach: in-fork OIDC provider vs proxy

Type: grilling
Status: resolved
Blocked by: 01, 02

## Question

Given the extension-point map (01) and proxy viability verdict (02), which approach do we commit to for Authentik OIDC-only login: an in-fork generic OIDC provider, a proxy/forward-auth setup, or a hybrid?

Decision criteria (from map Notes): upstream mergeability, ability to enforce OIDC-only, email-based auto-provisioning, admin password break-glass preserved, ongoing maintenance cost.

## Answer

**In-fork generic OIDC provider, written fresh.** (Decided with user, 2026-07-20.)

- Proxy/forward-auth ruled out by [Proxy / forward-auth approach viability](02-proxy-approach-viability.md): Plane consumes no identity headers → double login, never OIDC-only; breaks API keys, live-server websockets, public space links.
- **Generic OIDC**, not Authentik-specific: config surface = discovery URL + client id + client secret. Works with Authentik now, any OIDC IdP later; matches prior art (upstream PR #3341).
- **Written fresh against today's codebase**, modeled on `provider/oauth/gitea.py` (configurable host, `openid email profile` scopes); PR #3341 used only as a design reference (claims, endpoint shapes) — it predates 18 months of auth-app drift.
- Change surface per [Map Plane CE auth extension points](01-map-ce-auth-extension-points.md): ~10 new files + ~13 append-only edits; auto-provision-by-email already in `adapter/base.py`; OIDC-only kill switches already exist.

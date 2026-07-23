# 04 — Enforcing OIDC-only login

Type: grilling
Status: resolved
Blocked by: 03

## Question

How do we disable magic-link, password signup/login, and the other OAuth providers for workspace users — while keeping instance-admin email/password as break-glass? Which existing instance-config flags (e.g. magic-link / password toggles) cover this already, and what, if anything, must be added or patched in the chosen approach?

## Answer

**Config-only enforcement — zero enforcement code.** (Decided with user, 2026-07-20.)

Flag set for an OIDC-only deployment:

- `ENABLE_MAGIC_LINK_LOGIN=0` — enforced server-side (`provider/credentials/magic_code.py:66`, `MAGIC_LINK_LOGIN_DISABLED`).
- `ENABLE_EMAIL_PASSWORD=0` — enforced server-side (`provider/credentials/email.py:36`, `EMAIL_PASSWORD_AUTHENTICATION_DISABLED`).
- google/github/gitlab/gitea: left unconfigured (`IS_*_ENABLED=0`, no client keys) — buttons hidden, endpoints error as not-configured.
- `IS_OIDC_ENABLED=1`; `ENABLE_SIGNUP=1` — safe: with the above off, the only remaining signup path **is** the OIDC callback (auto-provision per `adapter/base.py` `complete_login_or_signup()`).

Break-glass verified: god-mode sign-in (`/api/instances/admins/sign-in/`, `plane/license/api/views/admin.py:269`) is a separate path that never checks `ENABLE_EMAIL_PASSWORD` — instance-admin email/password login survives untouched.

Accepted trade-off: a god-mode admin can re-enable magic link/password from the admin UI (`canDisableAuthMethod` guard only requires ≥1 method on). No hard-enforcement patch — keeps fork divergence at the provider addition only.

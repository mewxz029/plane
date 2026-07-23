# 07 — Logout & session lifetimes

Type: grilling
Status: resolved
Blocked by: 03

## Question

Now the approach is in-fork OIDC: should Plane sign-out also RP-initiate logout at Authentik (single logout), or end only the Plane session? And how should Plane's session lifetime relate to Authentik token/refresh lifetimes — accept independent expiry (like existing OAuth providers do), or enforce re-auth when the Authentik session ends?

## Answer

(Decided with user, 2026-07-20.)

- **Plane-only sign-out — no RP-initiated logout.** Matches every existing OAuth provider; `views/app/signout.py` untouched, no `OIDC_URL_ENDSESSION` key. Silent re-login after sign-out (Authentik SSO session still alive) is accepted, normal SSO behavior; users end the IdP session in Authentik itself.
- **Independent session lifetimes accepted.** Plane session: DB-backed, 7-day cookie (`SESSION_COOKIE_AGE`, env-tunable, `apps/api/plane/settings/common.py:377`), unrelated to Authentik token/session expiry — same trade-off as existing providers.
- Consequence documented for the spec's deprovisioning runbook: disabling a user in Authentik does **not** kill a live Plane session (up to 7 days). Mitigations: deactivate the user in Plane too, and/or set `SESSION_COOKIE_AGE` lower in deployment. No re-validation middleware.

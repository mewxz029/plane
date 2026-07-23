# 08 — Existing-user linking & edge cases

Type: grilling
Status: resolved
Blocked by: 03

## Question

Auto-provisioning links purely by email (`adapter/base.py`, gated by `ENABLE_SIGNUP`). Pin the edge-case rules: accounts previously created via magic link/password — silently linked on first OIDC login, or require anything? Email changes in Authentik (new email = new Plane account — acceptable?). Deactivated Plane users logging in via OIDC. Is verified-email enforcement from Authentik claims (`email_verified`) required before linking (research flagged this as the one security-critical requirement)?

## Answer

(Decided with user, 2026-07-20.)

- **Silent link accepted.** Pre-existing accounts (magic-link/password era): first Authentik login with matching verified email becomes that user with no confirmation step. Safe because `email_verified` is strict fail-closed (claims ticket) — the OIDC assertion, not possession of the old password, is the trust anchor. Zero code; standard SSO onboarding.
- **Email change: accept + runbook.** Plane links by email only (`adapter/base.py:317`), ignoring the stable `sub`. Changing an email in Authentik without updating Plane creates a duplicate user on next login (old account orphaned). Runbook rule for the spec: change the email in Plane at the same time as (or before) Authentik. No sub-first lookup patch — would touch the shared adapter flow.
- **Deactivated users: existing behavior kept, verified in code** — blocked with `USER_ACCOUNT_DEACTIVATED` (`adapter/base.py:326`, GHSA-rmmf-rj2q-3rrg guard on `last_logout_time`). Bot accounts likewise blocked (`BOT_USER_LOGIN_FORBIDDEN`).
- **`email_verified` enforcement**: already locked strict fail-closed in [Authentik provider & claims contract](05-authentik-claims-contract.md) — nothing further here.

# 06 — Assemble the hand-off spec

Type: grilling
Status: resolved
Blocked by: 03, 04, 05, 07, 08

## Question

Fold all decisions into `spec.md` at `.scratch/authentik-oidc-sso/spec.md`: chosen approach, full change list with file paths, Authentik configuration steps, instance-config/env wiring, OIDC-only enforcement, auto-provisioning rules, and open items intentionally left out (logout behavior, session lifetimes — pull from map fog if resolved by then). This ticket closes the map.

## Answer

Spec written: [spec.md](../spec.md) (2026-07-20). Folds all five decided tickets: approach (in-fork generic OIDC, gitea-modeled), config contract (3 explicit endpoint URLs + client id/secret + display name; strict email_verified), full change list (~10 new / ~13 append-only edited files, from the extension-points research), OIDC-only flag set with god-mode break-glass, provisioning/linking rules, logout/session stance, Authentik operator steps, runbooks (deprovision, email change, IdP outage), and the three fork-maintenance watch items. No fog left; map closed.

# Plane CE auth extension points — adding a generic OIDC provider (Authentik)

Researched 2026-07-20 against branch `preview`. All paths relative to repo root.

## TL;DR

Plane CE has **no plugin registry** for auth providers — every provider (google, github, gitlab, gitea) is wired by copy-paste at ~10 fixed touch points across backend, admin app, and both login frontends. Adding a generic OIDC provider means:

- **~7 new files** (backend provider class, 2 view modules, admin config components/pages, logo asset)
- **~12 edited files** (URL table, view exports, error-code table, instance config variable list, instance endpoint, adapter helpers, TS types, admin auth-mode map, web + space oauth hooks + error helpers)

All edits are _append-only additions to enumerations_ (new dict keys, new list entries, new union members, new URL paths), which is the low-merge-risk pattern — the same shape as the recent Gitea addition (`gitea.py` et al. is a perfect diff template: `git log --follow apps/api/plane/authentication/provider/oauth/gitea.py`). **Gitea is actually the closest existing template for generic OIDC** (host-configurable, already requests `openid email profile` scope); GitLab is second (host-configurable, id_token in token response). Google/GitHub are hardcoded-host variants.

---

## 1. Provider/adapter layer (backend)

### Class hierarchy

- `apps/api/plane/authentication/adapter/base.py` — `Adapter`: provider-agnostic. Owns email sanitization, signup gating (`ENABLE_SIGNUP`), avatar download, IDP sync, and **`complete_login_or_signup()`** (the auto-provisioning path, see §6).
- `apps/api/plane/authentication/adapter/oauth.py` — `OauthAdapter(Adapter)`: generic authorization-code flow. `get_user_token()` POSTs to `token_url`, `get_user_response()` GETs `userinfo_url` with `Authorization: Bearer`, `create_update_account()` upserts a `plane.db.models.Account` row keyed on `(user, provider, provider_account_id)`. Ctor takes `client_id, scope, redirect_uri, auth_url, token_url, userinfo_url, client_secret, code`.
- `apps/api/plane/authentication/provider/oauth/{google,github,gitlab,gitea}.py` — concrete providers.

### What a concrete provider class implements (contract)

Exactly three things (see any of the four existing files):

1. `__init__(self, request, code=None, state=None, callback=None)` — reads its config keys via `plane.license.utils.instance_value.get_configuration_value()` (DB `InstanceConfiguration` with env-var fallback), raises `AuthenticationException(<PROVIDER>_NOT_CONFIGURED)` if incomplete, builds `redirect_uri` from the request host (`/auth/<provider>/callback/`), builds `auth_url` with urlencoded params incl. `state`, then calls `super().__init__(...)`.
2. `set_token_data(self)` — exchanges `self.code` at `token_url` (grant_type=authorization_code) and normalizes into `{access_token, refresh_token, access_token_expired_at, refresh_token_expired_at, id_token}`.
3. `set_user_data(self)` — calls `get_user_response()`, **must enforce verified email** (GHSA-7j95-vh8g-f365 — every provider does this differently, see below), and normalizes into `{"email", "user": {provider_id, email, avatar, first_name, last_name, is_password_autoset: True}}`.

Class attributes: `provider` (slug string, also the `Account.provider` value and the `last_login_medium`) and `scope`.

### google vs github vs gitlab vs gitea — which is closest to generic OIDC?

| Aspect             | google.py                            | github.py                                      | gitlab.py                                                                                         | gitea.py                                                                            |
| ------------------ | ------------------------------------ | ---------------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Host               | hardcoded Google URLs                | hardcoded GitHub URLs                          | **configurable `GITLAB_HOST`**, URLs derived (`/oauth/authorize`, `/oauth/token`, `/api/v4/user`) | **configurable `GITEA_HOST`** with scheme validation + trailing-slash normalization |
| Scope              | Google userinfo scopes               | `read:user user:email` (+`read:org`)           | `read_user`                                                                                       | **`openid email profile read:user`**                                                |
| Email verification | `verified_email is True` in userinfo | separate `/user/emails` call, primary+verified | `confirmed_at` present                                                                            | separate `/emails` call, verified only                                              |
| Extra logic        | none                                 | org-membership gate (`GITHUB_ORGANIZATION_ID`) | none                                                                                              | email endpoint fallback                                                             |
| userinfo           | OAuth2 userinfo endpoint             | REST API                                       | REST API                                                                                          | REST API                                                                            |

Verdict: the ticket's hypothesis that **gitlab.py is closest to generic OIDC is half-true** — it is the original "configurable-host, no extra gymnastics" template. But **gitea.py is the better copy source**: it adds host scheme validation/normalization (needed for arbitrary Authentik URLs) and already uses OIDC-style scopes. A real `OIDCProvider` for Authentik would differ only in:

- config keys: `OIDC_HOST` (or discrete `OIDC_AUTHORIZE_URL`/`OIDC_TOKEN_URL`/`OIDC_USERINFO_URL`, or a discovery URL fetched once), `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, optional `OIDC_DISPLAY_NAME`.
- scope: `openid email profile`.
- userinfo mapping: standard OIDC claims `sub → provider_id`, `email`, `email_verified` (**must fail closed like google.py does**), `given_name`/`family_name`, `picture`.
- No provider-specific email endpoint needed — the OIDC userinfo endpoint returns claims directly, so the class is _shorter_ than any existing provider.

Note: `OauthAdapter.get_user_response()` assumes bearer-token userinfo JSON — fits OIDC userinfo exactly. There is no id_token JWT validation anywhere in CE (tokens are exchanged server-to-server over the code flow, which is acceptable); `id_token` is merely stored on `Account`.

**New file:** `apps/api/plane/authentication/provider/oauth/oidc.py` (~130 lines). Upstream-merge risk: **none** (new file; upstream never touches it — except repo-wide sweeps like the GHSA email-verification hardening, which you'd want to mirror manually).

### Small required edits in the adapter layer

- `apps/api/plane/authentication/adapter/oauth.py:49-59` — `authentication_error_code()` is an if/elif chain over provider slugs; falls through to `OAUTH_NOT_CONFIGURED` (which actually works fine for a new provider, but adding an `elif self.provider == "oidc"` branch gives distinct error codes). Merge risk: **low** (3-line elif append; conflicts only if upstream adds a provider in the same spot — trivially resolvable).
- `apps/api/plane/authentication/adapter/base.py:126-137` — `check_sync_enabled()` has a `provider_config_map` dict; add `"oidc": "ENABLE_OIDC_SYNC"` if profile-sync-on-login is wanted (optional; returns False if absent). Merge risk: **low** (1-line dict entry).
- `apps/api/plane/authentication/adapter/error.py:5-76` — `AUTHENTICATION_ERROR_CODES`: add `OIDC_NOT_CONFIGURED` and `OIDC_OAUTH_PROVIDER_ERROR` with unused numbers (existing OAuth block occupies 5104-5124; e.g. 5113 / 5126 are free). Merge risk: **medium-low** — upstream also appends codes here; pick numbers far from the current tail or accept an occasional trivial conflict. **Number collisions with future upstream codes are the real hazard**, since the numeric value is mirrored in the frontends.

## 2. URL / view wiring

Auth app is mounted at `/auth/` (`apps/api/plane/urls.py:22`).

- `apps/api/plane/authentication/urls.py` — per provider, 4 routes: `<provider>/` (initiate, web app), `<provider>/callback/`, `spaces/<provider>/`, `spaces/<provider>/callback/`. Add 4 paths + 4 imports. Merge risk: **medium-low** (import block + path list are append targets for every upstream auth change; conflicts are mechanical).
- `apps/api/plane/authentication/views/__init__.py` — re-exports every endpoint class; add 2 import lines. Merge risk: **low**.
- `apps/api/plane/authentication/views/app/oidc.py` (**new**) and `views/space/oidc.py` (**new**) — copy `views/app/gitlab.py` / `views/space/gitlab.py` verbatim, swap provider class + error codes. Each is a plain Django `View` pair:
  - Initiate: stores `host`/`next_path`/random `state` in session, checks `Instance.is_setup_done`, redirects to `provider.get_auth_url()`.
  - Callback: verifies `state` against session, requires `code`, `provider.authenticate()`, `user_login(...)`, redirect via `get_redirection_path`/`get_safe_redirect_url`. Space variant differs only in `is_app=False`/`is_space=True` and the `spaces/` callback path.
  - Merge risk: **none** (new files); mirror any future upstream hardening of the gitlab/gitea view templates.

No changes needed in `middleware/`, `session.py`, `rate_limit.py`, `utils/` (login, redirection_path, user_auth_workflow are provider-agnostic).

## 3. Instance configuration (keys: definition, storage, serving)

Three places know about provider config keys:

1. **Definition/seed** — `apps/api/plane/utils/instance_config_variables/core.py`: per-provider lists (e.g. `gitea_config_variables`, lines 114-145) aggregated into `core_config_variables` (line 235). Seeded into the `InstanceConfiguration` model by `apps/api/plane/license/management/commands/configure_instance.py` (runs at container start). Secrets flagged `is_encrypted: True`. Add an `oidc_config_variables` block (`OIDC_HOST` or explicit endpoint URLs, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` encrypted, `IS_OIDC_ENABLED`, optional `ENABLE_OIDC_SYNC`, optional `OIDC_DISPLAY_NAME`) + 1 line in the aggregate list. There is also `extended.py` (empty in CE — the EE hook point; an alternative low-conflict spot to define the OIDC block if you accept it living under the "extended" label). Merge risk: **low** (append-only; file changes rarely).
   - Note the asymmetry: gitea defines `IS_GITEA_ENABLED` in core.py, while `IS_GOOGLE_ENABLED`/`IS_GITHUB_ENABLED`/`IS_GITLAB_ENABLED` are auto-derived in `configure_instance.py:43-152` (set to "1" iff client id+secret already present, only when none of the `IS_*_ENABLED` keys exist yet). For OIDC, following the gitea pattern (plain seed, default "0") avoids touching `configure_instance.py` at all. Optionally add auto-derive logic there; if skipped, merge risk on that file: **none**.
2. **Serving to frontends (public)** — `apps/api/plane/license/api/views/instance.py` `InstanceEndpoint.get()` (`/api/instances/`, `AllowAny`, cached 2h): reads `IS_*_ENABLED` keys (lines 50-126) and exposes booleans `data["is_google_enabled"]` etc. (lines 132-137). Add `IS_OIDC_ENABLED` to the tuple + key list + `data["is_oidc_enabled"]`. If the login button label should be brandable ("Continue with Authentik"), also expose `oidc_display_name` here (mirrors `github_app_name`, line 140). Merge risk: **medium** — this function is a single positional-unpack tuple that upstream extends regularly; conflicts likely but mechanical. The `@cache_response` on both this and `InstanceConfigurationEndpoint` means config edits invalidate via the existing `@invalidate_cache` decorators — no new cache work.
3. **Serving to admin (private)** — `apps/api/plane/license/api/views/configuration.py` `InstanceConfigurationEndpoint` (`/api/instances/configurations/`, instance-admin only): generic — returns/patches **all** `InstanceConfiguration` rows by key, encrypts `is_encrypted` rows on write. **Zero changes needed**; new keys work automatically once seeded. Merge risk: **none**.

Reading values at runtime is always `get_configuration_value([{key, default: os.environ.get(...)}])` from `plane/license/utils/instance_value.py` — DB row wins, env var is fallback, so pure-env deployments work without touching the DB.

## 4. Admin app (apps/admin)

Provider config UI is enumerated in four places:

- `apps/admin/hooks/oauth/core.tsx` — `getCoreAuthenticationModesMap()`: one entry per auth mode `{key, name, description, icon, config: <XConfiguration/>, enabledConfigKey}`. Add an `oidc` entry. `apps/admin/hooks/oauth/index.ts` — `useAuthenticationModes()` ordered array; add `authenticationModes["oidc"]`. Merge risk: **low** (append-only map/array).
- `apps/admin/components/authentication/oidc-config.tsx` (**new**) — copy `gitlab-config.tsx` (58 lines): toggle bound to `IS_OIDC_ENABLED`, "configured" check on `OIDC_CLIENT_ID && OIDC_CLIENT_SECRET`, Edit/Configure link to `/authentication/oidc`.
- `apps/admin/app/(all)/(dashboard)/authentication/oidc/page.tsx` + `form.tsx` (**new**) — copy the `gitlab/` pair: form fields for host/endpoints + client id/secret + redirect-URI copy helper, saved via `updateInstanceConfigurations` (PATCH to the generic configuration endpoint).
- `apps/admin/app/(all)/(dashboard)/authentication/page.tsx` — no direct edit needed (renders whatever `useAuthenticationModes` returns). `apps/admin/helpers/authentication.ts` `canDisableAuthMethod` — verify it iterates the modes array generically (it takes `currentAuthModes`, so a new mode participates automatically in the "at least one method enabled" guard). Merge risk: **none/low**.
- Logo asset: `apps/admin/app/assets/logos/` + `apps/web/app/assets/logos/` + `apps/space/app/assets/logos/` need an authentik/oidc SVG (**new files**).

## 5. Shared TS types + web/space login gating

- `packages/types/src/instance/auth.ts` — four union types to extend: `TCoreInstanceAuthenticationModeKeys` (add `"oidc"`), `TInstanceAuthenticationMethodKeys` (add `"IS_OIDC_ENABLED"`), a new `TInstanceOidcAuthenticationConfigurationKeys` union folded into `TInstanceAuthenticationConfigurationKeys`, and `TCoreLoginMediums` (add `"oidc"`). Merge risk: **low** (append-only unions).
- `packages/types/src/instance/base.ts:52` — `IInstanceConfig` (the `/api/instances/` payload type): add `is_oidc_enabled: boolean` (+ `oidc_display_name?`). Merge risk: **low**.
- `apps/web/core/hooks/oauth/core.tsx` and `apps/space/hooks/oauth/core.tsx` (near-identical twins) — `useCoreOAuthConfig()`: `isOAuthEnabled` OR-chain (lines 31-37) + `oAuthOptions` array where each button is `{enabled: config?.is_<p>_enabled, onClick: window.location.assign(`${API_BASE_URL}/auth/<p>/...`)}`. Add the OIDC option to both files. Note: as of this branch, the space hook _also_ points at the app initiate endpoints (`/auth/gitlab/` etc., verified at `apps/space/hooks/oauth/core.tsx:44-78`) even though `spaces/`-prefixed initiate/callback endpoints exist server-side — mirror whatever the current gitlab entry does. Merge risk: **medium-low** — these files change when upstream adds providers/tweaks login UI; conflicts mechanical.
- Error-code surfacing: `packages/constants/src/auth/index.ts` (enum `EAuthenticationErrorCodes`, e.g. `GITLAB_NOT_CONFIGURED = "5111"`) and the per-app maps in `apps/web/helpers/authentication.helper.tsx`, `apps/space/helpers/authentication.helper.tsx`, plus `packages/utils/src/auth.ts`. Add `OIDC_NOT_CONFIGURED` / `OIDC_OAUTH_PROVIDER_ERROR` entries mirroring the backend numbers. Merge risk: **medium-low** (upstream appends here too; and the **numeric values must stay in sync with error.py forever** — document the pairing).

## 6. User provisioning path (auto-create/link by email)

`apps/api/plane/authentication/adapter/base.py` → `Adapter.complete_login_or_signup()` (lines 309-408), called from `OauthAdapter.authenticate()`:

1. `email = self.user_data["email"]` → `sanitize_email()`.
2. `User.objects.filter(email=email).first()` — **linking is purely by email**, no pre-existing Account row required. Any OIDC identity asserting a verified email of an existing user logs in as that user. This is why the per-provider verified-email checks are security-critical for Authentik too (`email_verified is not True` → raise `OAUTH_PROVIDER_UNVERIFIED_EMAIL`, fail closed like google.py:108).
3. Guards: deactivated accounts (`last_logout_time` set), bot accounts.
4. If no user: `__check_signup()` — auto-provisioning is allowed when `ENABLE_SIGNUP == "1"` **or** a `WorkspaceMemberInvite` exists for the email; otherwise `SIGNUP_DISABLED`. Then creates `User` (random password, `is_password_autoset=True`, `is_email_verified=True`), avatar upload, `Profile` row.
5. Optional `sync_user_data()` when `ENABLE_<PROVIDER>_SYNC == "1"` (returning users only).
6. `save_user_data()` (login stamps, reactivation), post-auth `callback` (`post_user_auth_workflow`), then `create_update_account()` stores tokens in `Account` keyed `(user, provider="oidc", provider_account_id=sub)`.

Nothing here needs modification for OIDC — requirement "must support auto-create" is already the default behavior gated by `ENABLE_SIGNUP`.

## 7. Existing flags for disabling magic-link / password login

Already present — no new work needed for "OIDC-only" deployments:

- `ENABLE_MAGIC_LINK_LOGIN` (default "0" in seed, "1" in runtime fallbacks) — enforced server-side in `apps/api/plane/authentication/provider/credentials/magic_code.py:66` (`MAGIC_LINK_LOGIN_DISABLED`), surfaced as `is_magic_login_enabled` in `/api/instances/`.
- `ENABLE_EMAIL_PASSWORD` (default "1") — enforced in `provider/credentials/email.py:36` (`EMAIL_PASSWORD_AUTHENTICATION_DISABLED`), surfaced as `is_email_password_enabled`.
- `ENABLE_SIGNUP` — gates auto-provisioning (see §6).
- Admin UI toggles for both exist (`email-config-switch.tsx`, `password-config-switch.tsx`) with the `canDisableAuthMethod` guard requiring ≥1 method to stay enabled — an enabled OIDC mode counts, so magic+password can both be turned off once OIDC is on.

## 8. Change-surface summary

**New files (~10):**

| File                                                                         | Copy from                                                       |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `apps/api/plane/authentication/provider/oauth/oidc.py`                       | `gitea.py` (host handling) + `google.py` (email_verified check) |
| `apps/api/plane/authentication/views/app/oidc.py`                            | `views/app/gitlab.py`                                           |
| `apps/api/plane/authentication/views/space/oidc.py`                          | `views/space/gitlab.py`                                         |
| `apps/admin/components/authentication/oidc-config.tsx`                       | `gitlab-config.tsx`                                             |
| `apps/admin/app/(all)/(dashboard)/authentication/oidc/page.tsx` + `form.tsx` | `gitlab/` pair                                                  |
| logo SVG in `apps/admin`, `apps/web`, `apps/space` asset dirs                | —                                                               |

**Edited files (~13), all append-only:**

| File                                                                                                                          | Edit                                          | Merge risk                      |
| ----------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- | ------------------------------- |
| `apps/api/plane/authentication/urls.py`                                                                                       | +4 routes, +2 imports                         | medium-low                      |
| `apps/api/plane/authentication/views/__init__.py`                                                                             | +2 imports                                    | low                             |
| `apps/api/plane/authentication/adapter/error.py`                                                                              | +2 error codes                                | medium-low (number collisions)  |
| `apps/api/plane/authentication/adapter/oauth.py`                                                                              | +elif in `authentication_error_code()`        | low                             |
| `apps/api/plane/authentication/adapter/base.py`                                                                               | +1 dict entry `check_sync_enabled` (optional) | low                             |
| `apps/api/plane/utils/instance_config_variables/core.py` (or `extended.py`)                                                   | +oidc block                                   | low                             |
| `apps/api/plane/license/api/views/instance.py`                                                                                | +key in tuple/list, +`is_oidc_enabled`        | medium (tuple-unpack conflicts) |
| `packages/types/src/instance/auth.ts`                                                                                         | +union members                                | low                             |
| `packages/types/src/instance/base.ts`                                                                                         | +`is_oidc_enabled`                            | low                             |
| `packages/constants/src/auth/index.ts`                                                                                        | +2 error enum entries                         | medium-low                      |
| `apps/admin/hooks/oauth/core.tsx` + `index.ts`                                                                                | +mode entry                                   | low                             |
| `apps/web/core/hooks/oauth/core.tsx`                                                                                          | +button, +OR-chain term                       | medium-low                      |
| `apps/space/hooks/oauth/core.tsx`                                                                                             | +button, +OR-chain term                       | medium-low                      |
| (`apps/web`/`apps/space` `helpers/authentication.helper.tsx`, `packages/utils/src/auth.ts` — error message strings, optional) | +2 entries each                               | low                             |

**Untouched:** configuration.py admin PATCH endpoint, session/middleware/rate-limit, provisioning logic, magic/password gating, `canDisableAuthMethod`.

**Overall merge-risk posture:** small and idiomatic — the diff is the same shape as upstream's own Gitea-provider commit series, concentrated in append-only enumerations. Highest ongoing costs: (a) keeping backend/frontend **error-code numbers** in sync, (b) `instance.py`'s positional tuple unpack conflicting on upstream additions, (c) manually mirroring any future security hardening upstream applies to the sibling provider files (they patch all four providers in sweeps, e.g. GHSA-7j95-vh8g-f365, and won't know about `oidc.py`).

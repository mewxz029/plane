# 02 — Proxy / forward-auth approach viability

Type: research
Status: resolved

## Question

Can a zero-code-change (or near-zero) proxy approach — oauth2-proxy, Authentik's proxy/forward-auth provider, or similar — deliver **OIDC-only** login to Plane CE, given that Plane issues its own session cookies and renders its own login page?

Investigate:

- Does any proxy/header-auth mechanism let Plane create a session without its own login flow? (Plane has no remote-user/header auth in CE — confirm.)
- Prior art: community forks, patches, GitHub issues/discussions about OIDC on Plane CE (e.g. makeplane/plane issues, third-party forks, blog posts). What did others do and how did it hold up?
- Authentik-side options: OAuth2 provider vs proxy provider; what each requires from the app.
- Failure modes: double login (Authentik then Plane), API/webhook paths broken by proxy auth, websocket (live server) interference.

Deliver: findings file at `.scratch/authentik-oidc-sso/research/proxy-approach-viability.md` — verdict (viable / viable-with-caveats / not viable) with evidence links, plus a short list of the strongest prior-art references for the in-fork alternative.

## Answer

**Verdict: not-viable.** Plane CE has zero header/remote-user auth: providers are only email/magic-code + google/github/gitlab/gitea OAuth, `AUTHENTICATION_BACKENDS` is `ModelBackend` only, and nothing consumes `REMOTE_USER` or `X-authentik-*`/`X-Forwarded-*` identity headers. Authentik's proxy/forward-auth provider only injects headers the app must consume — so in front of Plane it produces a guaranteed double login (Authentik gate, then Plane's own login page/session), never OIDC-only. It also breaks non-browser paths (API keys, integration callbacks, mobile) unless bypass rules re-expose Plane's native auth, complicates live-server websockets, and blocks public "space" links. Upstream keeps OIDC paid (Pro/Business docs; issue #413 closed not-planned; PR #3341 with a full Authentik-tested OIDC impl closed unmerged; issue #8047 re-paywalling still open). All prior art converges on the in-fork Django OIDC provider (PR #3341 / torbenraab-plane fork, archived 2025; bitbay/plane-oidc, stale 2024) — patch the auth app, don't proxy.

Full findings with evidence links: `.scratch/authentik-oidc-sso/research/proxy-approach-viability.md`

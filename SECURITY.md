# Security

What is in place, what is not, and what you must do. Review this before going live.

## Controls implemented

**Authentication and sessions**
- Passwords hashed with scrypt (per-user salt); constant-time comparison; unknown emails cost the same time as wrong passwords.
- Short-lived access token (30 min) kept **in memory only** (never localStorage/sessionStorage), so injected script cannot read it from storage.
- Refresh token only in an **HttpOnly, Secure, SameSite=Strict** cookie scoped to `/api/token`; JavaScript cannot read it, other sites cannot send it. Sessions slide for 7 days.
- Tokens carry a version: **changing a password signs out every device and invalidates every token.** Deactivating a user blocks them immediately.
- Login lockout stored in the database (works across restarts and several servers): 5 failures per account and 30 per IP per 15 minutes, answered with HTTP 429. Changing a password also requires the current password and is lockout-protected.
- Production refuses to start with a missing or short `SECRET_KEY`; the first admin password is never generated or printed in production.

**Authorization (role matrix)**
| Area | Seller Admin | Manager | Inventory Clerk | Support |
|---|---|---|---|---|
| Dashboard, product/order/transaction lists, categories, inventory, inbox (read) | yes | yes | yes | yes |
| Add stock, categories/attributes, adjust inventory, create purchase orders | yes | yes | yes | no |
| Approve/reject reviews, reply in inbox | yes | yes | no | yes |
| Earnings, withdrawals, refunds, sales reports, staff list | yes | yes | no | no |
| Create/disable staff, coupons, suppliers; request withdrawals; decide refunds | yes | yes | no | no |
| Add or change a Manager | yes | no | no | no |
The Seller Admin account cannot be deactivated through the API. Every API route requires a login; the checks are on the server (the screens also show errors if a role is refused).

**Transport, browser and caching**
- HTTPS-only in production (HSTS). Strict Content-Security-Policy (`script-src 'self'`, no inline scripts, no third-party hosts; the font is bundled), `X-Frame-Options: DENY`, `nosniff`, no referrer, permissions policy, `noindex`.
- Every API response is `Cache-Control: no-store`, so a browser, CDN or proxy never keeps private data. (Vercel's CDN can cache proxied responses; this header prevents it.)
- API documentation endpoints are disabled in production. Request bodies over 1 MB are refused. CORS uses explicit origins only (none by default in production).

**Data**
- SQLAlchemy ORM with bound parameters (no string-built SQL). Strict request validation (types, lengths, patterns, ranges, dates). CSV exports neutralise spreadsheet formulas.
- Withdrawals store only a masked account (`****1234`) and are serialised with a database lock on PostgreSQL so the same balance cannot be spent twice.
- PostgreSQL schema managed by Alembic migrations; the same 15 tests pass on SQLite and PostgreSQL.

**Supply chain and quality**
- Exact dependency versions pinned; `pip-audit` and `npm audit` report no known vulnerabilities (at the time of writing); CI runs tests, builds and both audits on every push.
- Sample-data code is not in the production build (checked: the bundle contains no demo records, no token storage and no outside hosts).

## Known limits (not implemented)
- **No two-factor authentication** and **no email-based password reset** (an admin can reset a password; see DEPLOYMENT.md). Add MFA before storing anything sensitive beyond this shop data.
- Refresh tokens are not individually revocable (a password change revokes all). There is no audit-log table for business actions.
- Lockout by IP relies on the host forwarding the real client IP (`X-Forwarded-For`); behind some proxies all users can look like one IP. The per-account limit still applies.
- No web application firewall, bot protection or per-route rate limiting beyond login. Put the API behind your host's protections if you expect abuse.
- Payouts, payments and customer-facing order intake are **not** part of this project. Do not store full card or bank numbers; use a payment provider.
- Not independently penetration-tested. The checks above were run by the author (automated tests, a live production-mode run on PostgreSQL, bundle and header inspection), not by a third party, and nothing has been exercised on the real Vercel, Netlify or Render services.

## Free-tier notes
- Free hosting has no uptime guarantee and no managed backups you control: export the database yourself (`pg_dump`, see DEPLOYMENT.md) and keep the file private; it contains personal data and password hashes.
- The Neon connection string is a secret equal in power to the database itself. Keep it only in the host's settings.

## Before launch checklist
- [ ] Unique `ADMIN_PASSWORD` (12+ chars) and a generated `SECRET_KEY`; both only in the host's settings.
- [ ] `APP_ENV=production`; `scripts/verify-deployment.sh` all PASS on the live site.
- [ ] A backup taken and a restore tested.
- [ ] Uptime monitor on `/api/health` (optional on free plans; see DEPLOYMENT.md).
- [ ] Staff accounts created with the least role needed; shared accounts avoided.
- [ ] Consider your own checks: privacy policy, data retention, and legal requirements for the data you store.

## Reporting a vulnerability
Tell the owner of this deployment privately (not in a public issue) with steps to reproduce.

# Deploying Sellzy for free (Render + Neon)

## 0. The plan, and why

```
Browser ──► https://sellzy-xxxx.onrender.com   ONE Render web service: the website AND the API (same address)
                       │
                       ▼
            Neon PostgreSQL (free)             your data
```

- **Render free web service** runs the whole app. Because the site and the API share one address, there is no proxy, no CORS and the login cookie just works.
- **Neon free PostgreSQL** keeps your data. Render's own free database is *not* used: according to Render's documentation it expires 30 days after creation and is then deleted. Render's free services also have no persistent disk, so a local database file would be wiped on every deploy (the app refuses to start in production with SQLite for that reason).
- **Vercel's free plan is for non-commercial, personal use only** (Vercel's terms), so it is not suitable for a business tool. **Netlify's free plan allows commercial use**; it is an optional alternative for the website only (section 7).

### What "free" means here (check the providers' pages, these change)
| | Limit | What you will notice |
|---|---|---|
| Render free web service | Sleeps after 15 minutes without traffic; waking takes about a minute; 750 free hours per month; no shell access; no persistent disk | The first visit after a quiet period is slow. Then it is fast. |
| Neon free database | 1 GB storage; 100 compute hours per month; sleeps after 5 minutes idle (the app reconnects automatically) | The first query after a pause is a little slower. |
| Both | No uptime guarantee, no managed backups you control | **You must export your data yourself** (section 8). |

Free plans are good for starting, testing and small shops. When the business grows, upgrade the Render service (keeps it awake) and Neon plan; nothing in the code changes.

## 1. Before you start
- Free accounts on **GitHub**, **Neon** (neon.com) and **Render** (render.com).
- **Git** installed. On Windows use **Git Bash**.
- Unzip the project and open a terminal in the `sellzy` folder. Run `make test` once if you can (README). It must pass.

## 2. Put the project on GitHub
Create a new **private, empty** repository on GitHub, then:
```bash
git init && git add . && git commit -m "Sellzy"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/sellzy.git
git push -u origin main
```
`.env` is git-ignored. **Never commit secrets.**

## 3. Create the database on Neon
1. Sign up at neon.com, then **Create project**. Choose the region closest to your users and to the Render region you will pick (for East Africa, Frankfurt is usually the nearest of Render's regions; choose the matching European region on Neon if offered).
2. On the project page click **Connect** and copy the connection string. It looks like `postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require`.
3. Use the **direct** connection (host without `-pooler`). Keep the whole string including `?sslmode=require`. Treat it like a password: it is only ever pasted into Render's settings, never into GitHub.

## 4. Deploy on Render
1. Render -> **New +** -> **Blueprint** -> connect GitHub -> pick your repository. Render reads `render.yaml` and shows one web service, `sellzy`, on the **Free** plan.
2. It asks for three values:
   - `DATABASE_URL`: the Neon string from step 3.
   - `ADMIN_EMAIL`: the email you will sign in with.
   - `ADMIN_PASSWORD`: 12+ characters, unique, from a password manager. It is used once to create the first admin. (`SECRET_KEY` is generated for you.)
3. **Apply**. The first build takes several minutes. When the service shows **Live**, open **Logs**: you should see the database migrations run and `Admin created: ...`, with no errors.
4. Open your address (like `https://sellzy-xxxx.onrender.com`). You should see the Sellzy sign-in page. (The first load may take about a minute.)

## 5. Verify the live site
```bash
sh scripts/verify-deployment.sh https://sellzy-xxxx.onrender.com
```
Every line must say `PASS`. Then in the browser:
1. Sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
2. DevTools -> Application -> Cookies: `sellzy_refresh` must be **HttpOnly, Secure, SameSite=Strict**.
3. **Reload: you must stay signed in.**
4. Account menu -> **Change password**.

### Optional: keep it awake
To avoid the slow first visit, create a free monitor (for example at uptimerobot.com) that requests `https://sellzy-xxxx.onrender.com/api/health` every 5 minutes. One always-awake service uses about 744 of the 750 free hours per month, so it only fits if it is the only free service in your Render workspace. Check Render's current terms before relying on this.

## 6. First-time setup and the data you will see
- **Users:** Staff User -> Add Staff (roles in SECURITY.md; passwords 10+ characters).
- **Catalog:** Categories & Attributes -> add categories; then Stock Products -> Add Stock (warehouses are created the first time you type one).
- **Suppliers:** no screen yet. Add one with the API:
  ```bash
  SITE=https://sellzy-xxxx.onrender.com
  TOKEN=$(curl -s $SITE/api/token -H 'content-type: application/json' -d '{"email":"YOU","password":"PASSWORD"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access'])")
  curl -X POST $SITE/api/suppliers -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"name":"Acme Supplies"}'
  ```
- **Not created by this project:** customer **orders, transactions, earnings, refund requests, reviews and inbox messages** come from a customer-facing storefront or payment provider. Until something writes to those tables, those pages stay empty.
- **Demo data** is for local development only; the server refuses it in production.
- New demo-seed runs provision `WarehouseStock` for the products they create. Older initialized databases may contain products without a stock projection; rerunning the current seed does not backfill them. Those products remain `missing` inventory, and legacy `Product.quantity` / `Product.reserved` values are not verified stock. Any future adoption must explicitly validate each product's warehouse assignment and quarantine invalid or ambiguous records; do not infer verified inventory by silently copying legacy quantities.
- **M1 warehouse rule:** each product has one assigned operational warehouse (`Product.warehouse_id`), and its `WarehouseStock` projection and adjustments must use that warehouse. Multi-warehouse inventory, transfers, and cross-warehouse allocation are outside M1 scope and require a separate architectural extension.
- **Withdrawals** are recorded with a masked account (`****1234`) as Pending; paying them out is outside this project.

## 7. Optional: website on Netlify instead (free, commercial use allowed)
Only if you want the website on Netlify's network. Netlify forwards `/api` to Render, so everything else stays the same.
1. `sh scripts/configure-deploy.sh https://sellzy-xxxx.onrender.com`, commit and push.
2. Netlify -> **Add new site** -> import the repository -> **Base directory: `frontend`** (settings come from `netlify.toml`) -> Deploy.
3. Run `scripts/verify-deployment.sh` on the Netlify address and do the reload test in section 5.
**Caveats:** Netlify proxy requests time out after 26 seconds, which is shorter than a cold start of the free Render service, so the first request after a quiet period can fail until it wakes up. Some users also report that cookies from a proxied API are not always kept; if you are signed out on every reload, use the single-service setup above. Vercel's free plan is non-commercial only (see section 0).

## 8. Operating it
- **Back up your data yourself** (free plans give you no managed restore). From your computer, with PostgreSQL client tools installed:
  ```bash
  pg_dump "YOUR_NEON_CONNECTION_STRING" > sellzy-backup-$(date +%F).sql
  ```
  Do this at least weekly and keep the file somewhere safe and private. To restore into an empty database: `psql "CONNECTION_STRING" < sellzy-backup.sql`. Test a restore once.
- **Updates:** push to GitHub and Render redeploys. Database migrations run automatically at start.
- **Database changes:** edit `backend/app/models.py`, then `cd backend && alembic revision --autogenerate -m "describe change"`, review the file, commit.
- **Forgotten admin password** (free Render has no shell, so run this on your computer against Neon):
  ```bash
  cd backend && python3 -m venv ../.venv && ../.venv/bin/pip install -q -r requirements.txt
  DATABASE_URL="YOUR_NEON_CONNECTION_STRING" SECRET_KEY="any-32-or-more-characters-here-xxxxxxxx" ../.venv/bin/python - <<'PY'
  import getpass
  from app.db import SessionLocal
  from app.models import User
  from app.security import hash_password
  db = SessionLocal(); u = db.query(User).filter_by(email="you@example.com").one()
  u.password_hash = hash_password(getpass.getpass("New password: ")); u.token_version += 1; db.commit()
  PY
  ```
- **Rotating secrets:** change `SECRET_KEY` in Render's Environment tab (everyone is signed out). Change a user's password from the account menu (signs out their other devices). If the Neon string ever leaks, reset the database password in Neon and update `DATABASE_URL`.
- **Dependencies:** `make audit` shows known vulnerabilities; run `make test` before deploying updates.
- **Growing out of free:** in Render set `plan: starter` (stays awake) and upgrade Neon when you near its limits. No code changes.

## 9. Troubleshooting
| Symptom | Likely cause and fix |
|---|---|
| First visit is slow (up to about a minute) | Normal on Render free after 15 idle minutes. Use the optional keep-awake monitor or upgrade. |
| Render log: "SQLite is not allowed..." | `DATABASE_URL` is missing or wrong. Paste the Neon string in Render -> Environment. |
| Render log: "SECRET_KEY must be..." / "Set ADMIN_PASSWORD" | Check those variables in Render -> Environment. |
| Render log: connection or SSL errors to the database | The Neon string must be the direct one and include `?sslmode=require`. No quotes or spaces around it. Check the Neon project is not deleted or suspended. |
| Pages say "Could not load..." | You are signed out, or the service is waking up. Wait a minute, reload, sign in again. A 403 means your role cannot view that page. |
| Reload signs you out | The cookie was not stored: use the `https://` address (not http) and the single-service setup. |
| "Too many failed attempts" | Intentional lockout (5 per account, 30 per IP, per 15 minutes). Wait. |
| Blank white page | DevTools console. A crash shows "Something went wrong" with the message. A CSP error means a change added an inline script or outside host. |

## 10. Sources for the free-tier facts above
Render: render.com/docs/free (free web service sleep, 750 hours, free database expires after 30 days, no persistent disk). Neon: neon.com/faqs/free-plan-limits-and-quotas (1 GB storage and 100 compute hours per project, scale to zero after 5 minutes). Vercel: vercel.com/docs/plans/hobby (non-commercial use only). Provider limits change; confirm before you rely on them.

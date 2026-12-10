# GBOB Master

Responsive GBOB business-management website with a FastAPI backend and PostgreSQL persistence. Vendors, clients, guest-post orders, websites, backlinks, client communication notes, team members, and tasks use dedicated database tables. Remaining workspace modules continue to use the transitional JSON state store while later phases move them to normalized tables.

This repository is website-only. The optional Progressive Web App features run in the browser; there are no native Android or iOS application projects.

## Project structure

- `app/` contains the FastAPI entry point and database modules; `app/routes/` and `app/services/` are package folders for backend organization.
- `frontend/` contains `index.html`, CSS, JavaScript, and browser assets.
- `alembic/` and `alembic.ini` contain database migrations and configuration.
- `tests/` contains backend tests.
- `requirements.txt` and deployment configuration stay at the repository root.

## Run locally with PostgreSQL

1. Copy `.env.example` to `.env` if you do not already have `.env`; otherwise update its values. Set unique values for `POSTGRES_PASSWORD`, `SECRET_KEY` (at least 32 characters), and `ADMIN_PASSWORD` (at least 10 characters). Keep the password and port in `DATABASE_URL` consistent with `POSTGRES_PASSWORD` and `POSTGRES_PORT`.
2. Start PostgreSQL with Docker Desktop:

   ```powershell
   docker compose up -d
   ```

   Docker runs PostgreSQL 17 and maps its container port to host port `5434` by default, keeping the existing local PostgreSQL service on `5433` untouched. Keep `DATABASE_URL` pointed at the same host port as `DOCKER_POSTGRES_PORT` when switching the app to Docker.

3. Create and activate a Python environment, then install dependencies:

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. Apply database migrations and start the web server:

   Clear any stale `DATABASE_URL` override in the current PowerShell session so the app uses the value from `.env`:

   ```powershell
   Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
   .\venv\Scripts\python.exe -m alembic upgrade head
   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8002
   ```
5. Open <http://127.0.0.1:8002> and sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`.

The first successful server start creates the initial administrator account. Do not expose the development server directly to the internet.

## Free Render deployment (demo)

The [Render Blueprint](https://render.com/docs/infrastructure-as-code) in `render.yaml` builds the Dockerfile and creates a free web service and PostgreSQL database. Push this project to a GitHub repository, then create a Blueprint in Render from that repository and provide the requested environment values, including a strong `ADMIN_PASSWORD` and the Google OAuth client ID and secret. Render generates `SECRET_KEY`. Keep these values private. The container runs the backend Alembic migrations before starting the app.

Render's [free-tier limits](https://render.com/docs/free) mean the web service sleeps after 15 minutes without traffic, so its first request after idle can take about a minute. The free PostgreSQL database has a 1 GB limit, no backups, and expires 30 days after creation; Render deletes it after a further 14-day grace period unless upgraded. This setup is for a demo, not durable production hosting. Back up or upgrade the database before it expires. Free web-service filesystems are temporary, so the app must use PostgreSQL rather than local SQLite.

New users can create accounts from the sign-in screen. Each account receives a separate private workspace; existing records are migrated to the existing administrator's workspace. The administrator can create team and vendor accounts inside that workspace.

After the Render service is deployed, add these exact HTTPS callback URLs to the Google OAuth web client (replace the hostname with your Render service URL):

- `https://<your-service>.onrender.com/api/gmail/oauth/callback`
- `https://<your-service>.onrender.com/api/sheets/oauth/callback`

The application derives these callbacks from Render's `RENDER_EXTERNAL_URL`. If using a custom domain or another host, set `PUBLIC_BASE_URL` or set the corresponding `GOOGLE_OAUTH_REDIRECT_URI` and `GOOGLE_SHEETS_OAUTH_REDIRECT_URI` explicitly. Google OAuth consent must be configured for public users; Gmail read/send scopes may require Google verification, and users cannot connect Gmail while the consent screen is limited to a testing allowlist.

Browser/system push is optional and requires the three VAPID environment variables shown in `render.yaml`. Each user must opt in on each device; the Notifications page shows the current browser's subscription state and test-send result. Email notification delivery is not implemented.

## Development without Docker

Set `DATABASE_URL=sqlite:///gbob.db` in `.env`, then run `.\venv\Scripts\python.exe -m alembic upgrade head` and the same Uvicorn command. SQLite is for local development; use PostgreSQL for the intended deployment.

## Current implementation status

The PostgreSQL build now includes normalized vendor, order, CRM, website, backlink, team, task, Gmail, outreach, notification, payment, Sheets, activity, and vendor portal data.

- Gmail: multi-account OAuth, encrypted credentials, thread synchronization, inbox display with clear From/To and connected-mailbox details, sender/date filters (Today, Yesterday, last 7/30 days, month, and custom range), reply/send support, and Pub/Sub history synchronization. New-message notifications include sender, recipient, mailbox, and subject.
- Google Sheets: OAuth connection, spreadsheet/worksheet selection, import/export, and synchronization logs.
- Outreach: database-backed campaigns, approved-send gating, prospect records, and send tracking.
- Notifications and payments: persistent PostgreSQL records and notification center.
- Reports: PostgreSQL summary and Excel/CSV exports.
- Vendor access: vendor role accounts with orders restricted to the linked vendor.
- CSV import/export and Excel report export are available.

Gmail watch and the pull-based Pub/Sub worker require `GOOGLE_CLOUD_PROJECT`, `PUBSUB_TOPIC`, and `PUBSUB_SUBSCRIPTION`, plus Google Application Default Credentials with Pub/Sub subscriber access. Connect a Gmail account in the website, then run `python -m app.watch_gmail` to start or renew watches for connected accounts and `python -m app.pubsub_worker` in a separate process to consume notifications. The worker reads and advances each account's Gmail history cursor in PostgreSQL; it does not use a shared `history_id.json` file. The optional authenticated push endpoint additionally requires `GMAIL_PUBSUB_SECRET`. Reply classification uses local rules by default and optional `OPENAI_API_KEY` AI classification. Browser push requires `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, and `VAPID_CLAIMS_EMAIL` in `.env`; users then enable permission per browser from Notifications. Production delivery requires HTTPS (localhost is suitable for development); iPhone and iPad generally require the site to be installed as a PWA. Notification email delivery is not configured. Production HTTPS and Docker Desktop still require host infrastructure; the project includes Docker app/database services and a Dockerfile.

## Production and security

- Set strong `SECRET_KEY`, `ADMIN_PASSWORD`, and `POSTGRES_PASSWORD` values.
- Set `CORS_ALLOWED_ORIGINS` to exact browser origins.
- Set `FORCE_HTTPS=true` and `PUBLIC_DOMAIN` for HTTPS deployments.
- Start the base stack with `docker compose up -d --build`.
- Start HTTPS with `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build`.
- Caddy obtains and renews a public TLS certificate for `PUBLIC_DOMAIN`; the public domain must point to the server and ports 80/443 must be accessible.
- Run `.\backup.ps1` to create an encrypted-storage-independent PostgreSQL dump in `backups/`. Restrict and store backups securely.
- Sign-up and login sessions last 30 days. The browser stores the bearer token locally to sign in automatically on return; signing out removes it from this browser. Tokens are stateless, so signing out does not revoke sessions on other devices.
- Vendor and team role restrictions are enforced on business-state and portal endpoints.
#   g b o b - m a s t e r s - a p p - p r i v a t e 
 
 
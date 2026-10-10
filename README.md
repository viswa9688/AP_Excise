# AP Excise u-FIR

Foundation for the AP Excise Department unified FIR prototype. The database, API, and web shell are in place. Case intake, OCR, entity resolution, the network graph, and document drafting come later.

PostgreSQL 17 runs locally through Homebrew. The API and web app run on the host. Container packaging is deferred.

## Database (Mac)

Install PostgreSQL 17 and pgvector, then start the service:

```bash
brew install postgresql@17 pgvector
echo 'export PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH"' >> ~/.zshrc
brew services start postgresql@17
```

On an Intel Mac the prefix is `/usr/local/opt/postgresql@17/bin` instead of `/opt/homebrew`.

Create the dev role, the `ufir` database, and the `ufir_test` database:

```bash
make db-create
```

`make db-create` creates a local superuser named `ufir` with password `ufir` so migrations can install the `vector` extension. That role is for this machine only.

The first migration runs `CREATE EXTENSION IF NOT EXISTS vector`. pgvector does not need `shared_preload_libraries`.

## API

Requires Python 3.11 or newer. This Mac setup uses Homebrew `python3.11`.

```bash
cp .env.example .env
make api-setup
cd api
source .venv/bin/activate
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

- Health: <http://localhost:8000/health>
- API docs: <http://localhost:8000/docs>
- Seed runs only when `APP_ENV=dev`. It refuses to run in production, and the demo password is never applied there.
- In production the API exits on startup if `JWT_SECRET` is empty or still `dev-only-change-me`.

Demo accounts (dev seed only), password `Demo@12345`:

- `officer@example.com` — officer, Visakhapatnam
- `supervisor@example.com` — supervisor, Visakhapatnam and Guntur
- `admin@example.com` — admin, all districts

## Documents

Dev `.env` sets `OCR_PROVIDER=mock` and `LLM_PROVIDER=mock`. Sign in, open Upload, and choose a file from `sample_data/firs/`. The file is stored locally, then a fake OCR step and a fake extraction step run in the API process. No API key and no network call. The document page lists each kept field with a confidence word, the number, and the source words. A failed document can be retried from its page.

If either provider setting is missing or unrecognised, that side stays on mock and the upload page says so. `LLM_PROVIDER=sarvam` is the only way to send text to Sarvam chat. Set `SARVAM_API_KEY` and `SARVAM_LLM_MODEL` (for example `sarvam-105b`) in the environment. `OCR_PROVIDER=sarvam` sends the file to Sarvam Document AI digitise. `SARVAM_OCR_MODEL` is optional. The upload page warns that a Sarvam selection sends the file to an outside service, so only the fictional samples should be uploaded.

The demo failure control on the upload form forces the next attempt to fail once, so the error and the retry button can be checked.

## Web

```bash
make web-setup
cd web
npm run dev
```

Open <http://localhost:3000> and sign in with a demo account. The dashboard is empty on purpose.

Font size, high contrast, and English/Telugu are in the header. They are stored in the browser and, after login, on the user account.

## Tests

With PostgreSQL running and `make db-create` already done:

```bash
cd api && .venv/bin/pytest
cd web && npm test
```

API tests migrate `ufir_test` themselves. They do not delete users or audit rows.

## Layout

```
plans/          project plan
docs/           how later features plug in
sample_data/    fictional practice FIRs and their ground truth
scripts/        local database helper
api/            FastAPI application
web/            Next.js application
.cursor/rules/  conventions for later work
```

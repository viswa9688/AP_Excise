---
name: u-FIR foundation skeleton
overview: "Create a single-repo foundation for the AP Excise u-FIR prototype: Homebrew PostgreSQL 17 with pgvector, a FastAPI app with JWT auth and audit logging, and a Next.js shell with accessibility and English/Telugu from day one. No case, OCR, RAG, or graph features yet."
todos:
  - id: repo-skeleton
    content: Add .env.example, .gitignore, Makefile, docs, sample_data, and README for Homebrew Postgres 17
    status: in_progress
  - id: api-foundation
    content: "FastAPI app: config, models, Alembic migration, dev-only seed, JWT auth, rate limit, errors, health, audit, storage and provider stubs, startup recovery"
    status: pending
  - id: api-quality
    content: Ruff config and pytest smoke tests against ufir_test without deleting users or audit rows
    status: pending
  - id: web-shell
    content: "Next.js + Tailwind + shadcn shell: login, role-aware layout, placeholder routes, i18n, tokens, font size, contrast, skip link"
    status: pending
  - id: web-quality
    content: ESLint, Prettier, and Vitest smoke test for locale parity and accessible controls
    status: pending
  - id: cursor-rules
    content: Write always-apply .cursor/rules/ufir.mdc with stack, a11y, i18n, config, audit, permission, and production-guard conventions
    status: pending
isProject: false
---

# u-FIR foundation skeleton

Greenfield repo. Only the skeleton: config, database, auth, audit, provider/storage interfaces, and an accessible bilingual shell. No OCR, extraction, entity resolution, case view, graph, RAG, or document drafting.

Homebrew `pgvector` 0.8.7 builds the extension for PostgreSQL 17 and 18. This project standardizes on **PostgreSQL 17** everywhere (formula, README, Makefile, `DATABASE_URL`).

## Layout

```
AP_Excise_hackathon/
  README.md                 # Mac Postgres install + how to run each app
  .env.example              # every setting; copy to .env
  .gitignore
  Makefile                  # db-create (dev + test), api-setup, web-setup
  docs/architecture.md      # extension points; Docker deferred; BackgroundTasks limit
  sample_data/README.md     # future FIR samples live here
  .cursor/rules/ufir.mdc    # always-on project conventions
  api/                      # FastAPI
  web/                      # Next.js
```

Apps and PostgreSQL both run on the Mac. No Dockerfiles and no compose file. [docs/architecture.md](docs/architecture.md) states that container packaging is deferred to production hardening.

```mermaid
flowchart LR
  web[Next.js shell] -->|Bearer JWT| api[FastAPI]
  api --> db[(Postgres 17 pgvector)]
  api --> storage[Storage interface]
  storage --> disk[Local folder]
  api --> providers[OCR LLM Embeddings Speech]
  providers --> stubs[Stubs selected by env]
  api --> audit[Append-only audit_log]
```

## Database

Local Homebrew service, not a container.

README order:

1. `brew install postgresql@17 pgvector`
2. Put `postgresql@17` on `PATH` (`/opt/homebrew/opt/postgresql@17/bin`)
3. `brew services start postgresql@17`
4. `make db-create` — role `ufir` / password `ufir`, databases `ufir` and `ufir_test`
5. Note: `alembic upgrade head` runs `CREATE EXTENSION IF NOT EXISTS vector` in the target database. pgvector does not use `shared_preload_libraries`. Creating the extension needs a superuser; the Makefile grants that to the dev role for local use only.

[.env.example](.env.example) `DATABASE_URL`:

`postgresql+psycopg://ufir:ufir@localhost:5432/ufir`

Tests use `postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test`.

Alembic in [api/alembic](api/alembic). First migration:

- `CREATE EXTENSION IF NOT EXISTS vector` (no embedding columns yet)
- `districts` — `id`, `code`, `name_en`, `name_te`
- `users` — email, password hash, full name, `role` (`officer` | `supervisor` | `admin` via a check constraint), `district_id` nullable, `is_active` (default true), preference columns `locale` (`en`|`te`), `font_scale` (`sm`|`md`|`lg`), `high_contrast`. No delete path. Deactivate with `is_active = false`.
- Check: officer requires `district_id`; supervisor and admin must have `district_id` null
- `user_districts` — `user_id`, `district_id`, unique pair. Supervisors only. One supervisor, many districts.
- `cases` — `district_id`, `fir_number`, optional title, status, `created_by`
- `documents` — optional `case_id`, `district_id`, `storage_key`, filename, content type, size, `uploaded_by`, plus `processing_status` (`queued` | `running` | `failed` | `done`, default `queued`), `error_message`, `attempt_count` (default 0), `started_at`, `finished_at`
- `audit_log` — `occurred_at`, `actor_user_id`, `action`, `entity_type`, `entity_id`, `district_id`, `detail` jsonb (later: model, prompt version, input, output)

Append-only: a trigger rejects `UPDATE` and `DELETE` on `audit_log`.

Startup in the API lifespan: any document still `running` is set to `failed`, `finished_at` now, `error_message` “Job interrupted by process restart. Safe to retry.” `attempt_count` is left as-is (it was incremented when the attempt started). [docs/architecture.md](docs/architecture.md) states that FastAPI `BackgroundTasks` are in-process and drop work on restart, which is why this recovery exists.

Seed script [api/app/seed.py](api/app/seed.py), idempotent, **refuses to run unless `APP_ENV=dev`**:

- Districts: Visakhapatnam (`VSP`), Guntur (`GNT`), with English and Telugu names
- `officer@apexcise.local` in Visakhapatnam only (`users.district_id`)
- `supervisor@apexcise.local` with both districts in `user_districts` and `users.district_id` null
- `admin@apexcise.local` with no district
- One shared demo password, used only inside this script. It is never applied when `APP_ENV` is production.

Sync SQLAlchemy 2 + psycopg.

## Configuration

[api/app/config.py](api/app/config.py) uses pydantic-settings. Nothing else reads `os.environ` ad hoc. [.env.example](.env.example) lists:

- `APP_ENV=dev` (`dev` or `production`)
- `DATABASE_URL`, `JWT_SECRET` (placeholder `dev-only-change-me`), `JWT_EXPIRE_MINUTES`, `CORS_ORIGINS`
- `LOGIN_RATE_LIMIT_WINDOW_SECONDS` (900), `LOGIN_RATE_LIMIT_PER_IP` (30), `LOGIN_RATE_LIMIT_PER_EMAIL` (10)
- `STORAGE_BACKEND=local`, `STORAGE_LOCAL_PATH`
- `OCR_PROVIDER`, `LLM_PROVIDER`, `EMBEDDING_PROVIDER`, `SPEECH_PROVIDER` (default `sarvam`)
- `SARVAM_API_KEY`, `SARVAM_BASE_URL`, and separate model env vars for OCR, chat, embeddings, and speech (empty strings allowed; names are never written in code)
- `NEXT_PUBLIC_API_URL` for the web app

On startup, if `APP_ENV=production` and `JWT_SECRET` is empty or equal to `dev-only-change-me`, the process exits before serving.

## API

[api/app/main.py](api/app/main.py): title “u-FIR API”, CORS, handlers so every error is `{ "error": { "code", "message", "details" } }`. OpenAPI at `/docs`.

- `GET /health` — app up and `SELECT 1`
- `POST /auth/login` — email + password, bearer JWT
- `GET /auth/me` — current user, role, officer district, supervisor district ids
- `PATCH /auth/me/preferences` — locale, font scale, high contrast

Login flow:

1. In-memory fixed window (no Redis) keyed by client IP and by normalized email. Over the limit returns 429 `rate_limited` with a clear message. The limiter is per process and resets on restart; say so in architecture docs.
2. Bad password or unknown email writes `auth.login_failed`. `detail` includes the email attempted and never the password. `actor_user_id` is set when the email matches a user, otherwise null.
3. Success writes `auth.login` and returns the token.

Inactive users cannot log in (`auth.login_failed`, no token).

Preference updates write `user.preferences_updated` with the new locale, font scale, and contrast. No secrets in `detail`.

Passwords with pwdlib (argon2). JWT with PyJWT (HS256). Dependencies in [api/app/auth/permissions.py](api/app/auth/permissions.py): `get_current_user`, `require_roles(...)`, and `assert_district_access(user, district_id)`.

- admin: every district
- officer: only `users.district_id`
- supervisor: only districts in `user_districts`

UI hiding is not authorization.

Storage: [api/app/storage/base.py](api/app/storage/base.py) protocol (`save`, `open`, `delete`) and a local-folder implementation chosen by `STORAGE_BACKEND`.

Providers: protocols in [api/app/providers/base.py](api/app/providers/base.py) for OCR, LLM, embeddings, and speech. A registry reads the provider name from settings. `sarvam` classes read key, base URL, and model name from settings and raise `NotImplementedError` on call. Unknown names fail at startup. No vendor SDK yet.

Audit helper [api/app/audit/service.py](api/app/audit/service.py): `record(session, actor, action, entity_type, entity_id, district_id, detail)`. Later AI calls pass model, prompt version, input, and output in `detail`.

## Web shell

`create-next-app` (TypeScript, Tailwind, ESLint, `src/`, App Router) then shadcn/ui (button, input, label, card). i18next + react-i18next. Locales: [web/src/locales/en.json](web/src/locales/en.json) and [web/src/locales/te.json](web/src/locales/te.json). Every visible string uses a key. Noto Sans and Noto Sans Telugu via `next/font`, both in the font stack.

Design tokens in [web/src/app/globals.css](web/src/app/globals.css): colour and type as CSS variables. All sizes in `rem`. Root scale:

- `data-font-scale="sm|md|lg"` on `<html>` changes the root font size
- `data-contrast="high"` swaps to a high-contrast token set (black, white, yellow; text at least 7:1)
- A tiny inline script in the root layout applies saved preferences before paint

Shell ([web/src/components/shell.tsx](web/src/components/shell.tsx)):

- Skip-to-content link, then `header` / `nav` / `main`
- Real `<button>` and `<a>` only
- Visible `:focus-visible` ring
- Controls: A− / A / A+, high contrast, EN / TE, logout; `aria-pressed` where it is a toggle
- `html lang` follows the active locale
- Targets at least 2.75rem

Pages: `/login`, `/` empty dashboard, and placeholder routes `/cases`, `/upload`, `/people`, `/graph`, `/settings`. Authenticated layout shows the same nav to every role (Settings holds accessibility preferences). The header shows the user’s role. A client guard sends anonymous users to `/login`. The API remains the real boundary.

JWT in `sessionStorage`. Preferences write to `localStorage` immediately and, when logged in, to `PATCH /auth/me/preferences`, then reload from `/auth/me` so each account keeps its own settings.

## Rules file

[.cursor/rules/ufir.mdc](.cursor/rules/ufir.mdc) with `alwaysApply: true`, kept short. It records: stack (Homebrew PostgreSQL 17, no Docker, no Celery/Redis/Neo4j/Keycloak/Kubernetes), folder map, env-only config, production JWT startup guard, dev-only seed, call provider interfaces, audit every mutation including preference changes and `auth.login_failed` (email only, never the password), users are deactivated and never deleted, backend role and district checks (admin all, officer one, supervisor the assigned set), i18n in both languages, accessibility rules, Alembic-only schema changes, FastAPI `BackgroundTasks` instead of a queue, tests use `ufir_test` and must not delete users or audit rows.

## Quality

- API: Ruff (lint + format) and pytest. `TEST_DATABASE_URL` points at `ufir_test`. Tests migrate that database, insert their own users with unique emails, and never `DELETE` from `users` or `audit_log`. Other tables (cases, documents, `user_districts`, districts that no user references) may be removed. The in-memory rate limiter is cleared in the test fixture. Smoke coverage: `/health`, successful login writes `auth.login`, bad password writes `auth.login_failed` without a password in `detail`, rate limit returns 429, preference patch writes an audit row, supervisor access uses the district set, production config with the default JWT secret refuses to load.
- Web: ESLint, Prettier, and one Vitest test that locale files share the same keys and the skip link plus font-size controls are real buttons with accessible names.

## README done-when

Document, in order: Homebrew install and `brew services start`, `make db-create`, copy `.env.example` to `.env`, create the API venv, install, `alembic upgrade head`, `python -m app.seed` (dev only), `uvicorn app.main:app --reload --port 8000`, then `npm install` and `npm run dev` in `web/`. Include demo accounts, `/docs`, and `/health`.

## Assumptions

- Python 3.12 and npm. Sync SQLAlchemy, not async.
- PostgreSQL 17, even though the pgvector formula also builds for 18.
- The local dev role is a superuser so migrations can create the `vector` extension. That is a development convenience, not a production role.
- Login is email + password. JWT bearer in `sessionStorage`, not an httpOnly cookie.
- Login rate limits default to 30 attempts per IP and 10 per email per 15 minutes, in memory, per process.
- Officer district stays a single `users.district_id`. Only supervisors use `user_districts`.
- Preference columns live on `users`. `localStorage` mirrors them so the login screen and first paint stay correct.
- Sarvam adapters are wired to config and refuse to run until a later prompt implements them.
- Settings is visible to every role. No sample FIR files yet.
- Demo password is a single shared value printed in the README and used only by the dev seed script.

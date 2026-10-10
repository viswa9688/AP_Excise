# u-FIR architecture

This repository is the foundation for the AP Excise unified FIR prototype. Later features plug into the places below. They are not built yet.

Container packaging (Dockerfiles, compose) is deferred to production hardening.

## Where work lives

- `web/` is the officer-facing Next.js app. English and Telugu strings live in `web/src/locales/`.
- `api/` is the FastAPI app. Routes stay thin. Database access stays in SQLAlchemy models and dependencies.
- `api/app/providers/` is the only place that should learn a vendor SDK. Features call the OCR, LLM, embedding, and speech interfaces.
- `api/app/storage/` stores uploaded files. The local folder implementation is the default. An S3 or MinIO implementation can replace it by changing `STORAGE_BACKEND`.
- `api/app/audit/service.py` records who did what. AI calls later pass model, prompt version, input, and output in `audit_log.detail`.
- `api/app/auth/permissions.py` is the district and role check. Admin sees every district, an officer sees one district, a supervisor sees the districts in `user_districts`.
- `sample_data/` is for future FIR samples. Do not put secrets there.
- PostgreSQL 17 with pgvector holds the data. The `vector` extension is created by the first migration. There is no embedding column yet.

## Background work

Document processing uses FastAPI `BackgroundTasks`. Those tasks run inside the API process. If the process stops, unfinished work is lost. On the next startup, before any new upload, leftover rows are marked `failed` so an officer can retry:

- `running` means the process died mid-attempt. The message says the job was interrupted and is safe to retry. `attempt_count` stays as it was, because the attempt was already counted when it started.
- `queued` means the file was stored and the task never started. The message says processing never started because the server restarted, and that it is safe to retry. `attempt_count` is not increased, because an attempt never began.

This runs only at process start. It is not a timer. A document uploaded after startup stays `queued` until its own task runs. One API process is assumed: a second process starting later would treat the first process's fresh queue as abandoned.

There is no separate queue. Do not add Celery or Redis for this. OCR and extraction providers are selected by environment. `mock` returns canned text and never calls the network. `sarvam` stays unimplemented.

## Login limits

Login attempts are counted in memory for the current API process, per IP address and per email. The limits reset when the process restarts and are not shared across multiple processes.

## Production

`APP_ENV=production` refuses to start when `JWT_SECRET` is empty or still `dev-only-change-me`. The demo seed script runs only when `APP_ENV=dev`.

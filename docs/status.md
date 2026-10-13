# Current state

Facts from the code, the test run on 12 October 2026, and `sample_data/reports/resolution.md`, `sections.md`, `graph.md`, and `drafts.md`. Alembic revisions present: `0001_initial`, `0002_document_steps`, `0003_review`, `0004_resolution`, `0005_case_status`, `0006_case_summaries`, `0007_statutes`, `0008_graph_indexes`, `0009_drafts`.

## Features that exist

- Login, district-scoped document lists, and preference changes (locale `en` or `te`, font scale, high contrast). Failed logins are audited with the email and without the password. Users are deactivated, not deleted. `audit_log` is append-only.
- Upload of a PDF, JPEG, PNG, or WebP into local storage, optional case link, and a background job (`BackgroundTasks`) that runs OCR then field extraction. Startup marks leftover `queued` and `running` documents `failed` without increasing `attempt_count`.
- OCR: `mock` returns canned text and does not use the network. `sarvam` calls Document AI digitise. The digitise request sends the file and `output_format=json`. It does not send `SARVAM_OCR_MODEL`. A gzip results body is decompressed before it is read. WebP is refused on the Sarvam path before any network call. PDFs over 10 pages are split. Empty or unrecognised `OCR_PROVIDER` uses mock.
- Extraction: `mock` returns canned fields. `sarvam` calls chat completions. `sarvam-105b` uses `/v1/chat/completions`. The request sets `reasoning_effort` to null. Empty or unrecognised `LLM_PROVIDER` uses mock. An empty key or an empty model does not call the network.
- Review of a finished document: correct, confirm, revert, add a row, remove a row, complete, and reopen. Retry is refused once review has started. Completing a review queues resolution of that document after commit.
- Entity resolution of reviewed accused appearances: offline transliteration, a weighted scorer, a human queue, and People search, person, and queue screens. `RESOLUTION_AUTOLINK` defaults to false, so pairs that would auto-link wait on the queue. `TRANSLITERATION_PROVIDER=sarvam` stays on the offline transliterator and does not call the network.
- Cases: list, create, edit, status, attach and detach documents, and one overview built from reviewed values. A case summary is a draft of cited sentences, checked locally, and approved by a supervisor or admin. Suggested sections are read from an admin-loaded statute corpus, checked locally against that text, and accepted, rejected, or marked as needing legal advice by anyone who can see the case. One-term matches are kept and shown under weaker matches. The home page reads `GET /dashboard`. Settings is still a placeholder. The statute list is an admin page.
- Person network: from a person, Network shows reviewed phones, vehicles, cases, and an unconfirmed possible-match link. The same facts are listed as text. History lists that person's cases by offence date on the person page and on the network page. The Graph page links to People when no person is selected.
- Chargesheet and case-diary drafts on the case page. They are filled from the reviewed overview and accepted sections, versioned, and exported as Word or PDF. The generic template is not an official format. Mock mode writes the narrative offline.

## API endpoints

All routes except `GET /health` require a bearer token.

- `GET /health`
- `POST /auth/login`
- `GET /auth/me`
- `PATCH /auth/me/preferences`
- `GET /districts`
- `GET /dashboard`
- `GET /cases` (optional `district_id`, `status`, `q`)
- `POST /cases`
- `GET /cases/{case_id}`
- `PATCH /cases/{case_id}`
- `POST /cases/{case_id}/documents`
- `DELETE /cases/{case_id}/documents/{document_id}`
- `POST /documents/{document_id}/case`
- `DELETE /documents/{document_id}/case`
- `GET /cases/{case_id}/summary`
- `POST /cases/{case_id}/summary`
- `POST /cases/{case_id}/summary/{summary_id}/approve`
- `POST /cases/{case_id}/summary/{summary_id}/reject`
- `POST /cases/{case_id}/summary/{summary_id}/flags`
- `GET /cases/{case_id}/sections`
- `POST /cases/{case_id}/sections`
- `POST /cases/{case_id}/sections/{set_id}/suggestions/{suggestion_id}`
- `GET /statutes` (admin)
- `GET /providers`
- `GET /documents`
- `POST /documents` (multipart file, district, optional case, optional simulated failure)
- `GET /documents/{document_id}`
- `POST /documents/{document_id}/retry`
- `GET /documents/{document_id}/file`
- `GET /documents/{document_id}/review`
- `GET /documents/{document_id}/reviewed-record`
- `POST /documents/{document_id}/review/corrections`
- `POST /documents/{document_id}/review/confirmations`
- `POST /documents/{document_id}/review/reverts`
- `POST /documents/{document_id}/review/rows`
- `POST /documents/{document_id}/review/rows/remove`
- `POST /documents/{document_id}/review/complete`
- `POST /documents/{document_id}/review/reopen`
- `GET /people/status`
- `GET /people` (optional `q`)
- `GET /people/queue`
- `GET /people/{person_id}`
- `POST /people/queue/{decision_id}/confirm`
- `POST /people/queue/{decision_id}/reject`
- `POST /people/queue/{decision_id}/later`
- `POST /people/{person_id}/merge`
- `POST /people/appearances/{appearance_id}/split`
- `POST /people/decisions/{decision_id}/undo`
- `GET /people/{person_id}/history`
- `GET /people/{person_id}/network` (optional `limit`, `expand`)
- `GET /cases/{case_id}/drafts` (optional `kind`)
- `POST /cases/{case_id}/drafts`
- `PATCH /cases/{case_id}/drafts/{draft_id}`
- `POST /cases/{case_id}/drafts/{draft_id}/entries`
- `POST /cases/{case_id}/drafts/{draft_id}/approve`
- `POST /cases/{case_id}/drafts/{draft_id}/reopen`
- `GET /cases/{case_id}/drafts/{draft_id}/export` (optional `file_format`)

## Environment variables

Defaults are the values in `api/app/config.py` when the variable is unset. The API reads the repo-root `.env`. `DATABASE_URL` has no default.

| Variable | Default |
| --- | --- |
| `APP_ENV` | `dev` |
| `DATABASE_URL` | required |
| `JWT_SECRET` | `dev-only-change-me` |
| `JWT_EXPIRE_MINUTES` | `480` |
| `CORS_ORIGINS` | `http://localhost:3000` |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | `900` |
| `LOGIN_RATE_LIMIT_PER_IP` | `30` |
| `LOGIN_RATE_LIMIT_PER_EMAIL` | `10` |
| `STORAGE_BACKEND` | `local` |
| `STORAGE_LOCAL_PATH` | `data/uploads` |
| `OCR_PROVIDER` | empty (mock) |
| `LLM_PROVIDER` | empty (mock) |
| `EMBEDDING_PROVIDER` | `sarvam` |
| `SPEECH_PROVIDER` | `sarvam` |
| `SARVAM_API_KEY` | empty |
| `SARVAM_BASE_URL` | `https://api.sarvam.ai` |
| `SARVAM_OCR_MODEL` | empty (label only; not sent to digitise) |
| `SARVAM_OCR_LANGUAGE` | empty |
| `SARVAM_OCR_POLL_SECONDS` | `5` |
| `SARVAM_OCR_TIMEOUT_SECONDS` | `180` |
| `SARVAM_LLM_MODEL` | empty |
| `SARVAM_LLM_MAX_TOKENS` | `4096` |
| `SARVAM_EMBEDDING_MODEL` | empty |
| `SARVAM_SPEECH_MODEL` | empty |
| `MAX_UPLOAD_BYTES` | `15728640` |
| `MOCK_OCR_MODEL` | `mock-ocr` |
| `MOCK_LLM_MODEL` | `mock-extract` |
| `MOCK_STEP_DELAY_SECONDS` | `0.8` |
| `RESOLUTION_INCLUDE_UNREVIEWED` | `false` |
| `RESOLUTION_AUTOLINK` | `false` |
| `RESOLUTION_AUTO_MIN` | `85` |
| `RESOLUTION_REVIEW_MIN` | `45` |
| `TRANSLITERATION_PROVIDER` | `offline` |
| `GRAPH_NODE_CAP` | `40` |
| `GRAPH_NODE_STEP` | `40` |
| `GRAPH_DEPTH` | `2` |
| `GRAPH_WIDELY_SHARED` | `5` |

`APP_ENV=production` refuses to start when `JWT_SECRET` is empty or `dev-only-change-me`. The web app reads `NEXT_PUBLIC_API_URL` from `web/.env.local`. That name is not an API setting.

## Database tables

PostgreSQL database `ufir` for the app and `ufir_test` for tests. Tables:

- `districts`: `id`, `code`, `name_en`, `name_te`
- `users`: email, password hash, name, role, `district_id`, `is_active`, locale, font scale, high contrast
- `user_districts`: supervisor district assignments
- `cases`: district, FIR number, title, status
- `documents`: storage key, file metadata, processing status, review status and revision
- `document_steps`: OCR or extract attempt, provider, model, text, raw output, spans
- `field_corrections`: correct, confirm, revert, add, remove
- `persons`: id and created time
- `appearances`: person, document, accused path, district, offence year, facts JSON, status `active`, `provisional`, or `superseded`
- `resolution_decisions`: kind, score, reason codes, pair, moved ids, undo link
- `case_summaries`: append-only draft, the fact pack and hash, claims, dropped claims, prompt, model output, usage
- `case_summary_flags`: a flagged sentence and an optional comment
- `statute_corpora`: one row per admin load, warnings, source folder
- `statute_acts`: name, dates, source, synonym list
- `statute_provisions`: section, subsection, heading, body, page
- `section_suggestions`: one generation, fact pack and hash, suggestions, dropped rows, prompt, model output
- `section_decisions`: append-only accept, reject, or needs-legal-advice, tied to a suggestion and a corpus version
- `audit_log`: append-only action rows

There is no embeddings table and no graph table. The embedding and speech providers raise `NotImplementedError`. Migration `0008_graph_indexes` adds `appearances(status, person_id)` and `documents(case_id)`. The top three provisions with two or more case terms are offered, plus up to three that match on one term. One-term suggestions are shown under weaker matches. On 12 October 2026 the offline section evaluation, using the fictional Harbour Practice texts, recorded precision 0.52 and recall 1.00. The extra suggestions are listed in `sample_data/reports/sections.md`. The same day's network check passed 6 of 6 and is in `sample_data/reports/graph.md`.

## Tests

On 12 October 2026, `pytest` in `api/` reported 113 passed. `vitest` in `web/` reported 16 passed (locale key parity, shell controls, the sidebar and display menu, status badges, tab keyboard and a hidden draft field, copying a text selection into a new review row, date display, the network text list, and the drafts screen).

## Known gaps and unverified

- `sample_data/reports/` contains `resolution.md`, a mock `summary.md`, a mock `sections.md`, and `graph.md`. `evaluate_ocr.py` and `evaluate_extraction.py` have not left a report there. The summary and section scripts were not run against live Sarvam. The section report uses the fictional Harbour Practice texts and does not claim legal accuracy. Recall is 1.00 because one-term matches are now offered. Precision is 0.52 because those extra sections are counted as wrong when the case expected a narrower set. The previous two-term run on 11 October 2026 was precision 0.92 and recall 0.69.
- Real statute PDFs were not available. `python -m app.statutes.draft` extracts page text into a draft file and does not load it. Footnotes and amendment notes are not separated. The loader only stores checked text that splits on `Section <number> — <heading>` lines.
- Sarvam's public API index on 10 October 2026 has no embeddings endpoint. `EMBEDDING_PROVIDER` stays unused for section search.
- One uploaded file, `04-english-warp-gnt.jpg`, was sent to live Sarvam digitise and chat during development. The digitise JSON for that file had page text and no bounding boxes. The other eleven practice files were not scored against the live service in a saved report.
- Sending `model=sarvam-vision` to digitise was rejected by the live API with `MODEL_INVALID`. The current client does not send a model field.
- With reasoning left at the service default, a live chat call for that JPEG's text used the token budget on reasoning and returned no message text. The client now sends `reasoning_effort` null. That one document then returned fields.
- The Sarvam transliteration HTTP API is not called. Embeddings and speech are not implemented.
- People search, the queue, and a person page have no recorded browser pass for keyboard use, Telugu, a narrow width, or 200% zoom.
- After the review control was changed to copy selected words into the new-row inputs, that path was covered by the web unit test. It was not clicked in a browser.
- Settings still renders placeholder text. The Graph page links to People. The network picture was not clicked in a browser in this pass, including Telugu labels, high contrast, and 200% zoom. The redesigned shell, dashboard, case list, and tabbed case page were not clicked in a browser in this pass. Hidden-district linked cases and hidden similar cases are covered by the API test.
- The resolution report scores the offline scorer with automatic linking forced on. It does not open the People screens or the database.

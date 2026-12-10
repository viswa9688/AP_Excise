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

- `officer@example.com` — officer, East Godavari (where the crime register is)
- `officer.eg@example.com` — officer, East Godavari
- `officer.eluru@example.com` — officer, Eluru
- `officer.vsp@example.com` — officer, Visakhapatnam (only the small sample cases)
- `supervisor@example.com` — supervisor, all four districts
- `admin@example.com` — admin, all districts

## Crime register (test data)

`sample_data/register/TESTDATA.xlsx` is the department's fictional demo register: 5,098 cases from 15 Prohibition & Excise stations in East Godavari and Eluru, 2025 to 2026. Load it after the seed:

```bash
python -m app.register.load            # add --limit 500 for a quicker load
```

Each row becomes a case with its station, nature of crime, detecting officer, and map position, plus a reviewed register document whose text is the row written out. The register names every accused "Test Accused-N", so the loader gives each one a fictional identity in FIR style (name, S/o or W/o, age, occupation). It plants about 85 gangs and habitual offenders who come back across 3 to 8 cases at their station, sharing phone numbers and vehicles, a few suppliers caught with more than one gang, and 24 offenders booked at two or three stations (some in another district) under a different spelling at each ("K. Venkata Ramana", "Venkata Ramana Kona", "Kona Venkata Ramanna"), sometimes with the village spelled differently or a new phone. All names, phones and vehicle numbers are made up, and the result is the same on every run.

The import then runs matching. Accused are compared only when they share a phone, a vehicle, a name that sounds the same in a village that sounds the same, or a name and father's name; that takes about 10 seconds for the whole register. Each candidate is scored on name (spelling folded, initials checked), father's name, age, village, phone and vehicle. Nothing is linked automatically: likely matches wait in Review possible matches. An officer confirms a match inside their district; a match that crosses districts needs a supervisor who can open both. For the demo, about 60% of the planted spellings are confirmed already, so person pages show who linked each spelling, and the rest wait for review. A second run does nothing; `python -m app.register.load --replace` deletes the register cases and loads them again.

The Crime map (`/map`) places every case at the location recorded in the register on OpenStreetMap tiles drawn with Leaflet: a light (grey) and a standard street style from openstreetmap.org, the Humanitarian style hosted by OpenStreetMap France, and OpenTopoMap terrain. None needs an API key. Cases are coloured by kind of offence, cases with a repeat offender get a dark ring, and filters cover kind, year and repeat offenders only. A hotspot view groups nearby cases, the busiest stations are listed beside the map, and `/map?person=<id>` (the Map button on a person's page) joins that person's cases in date order across stations. District limits apply as everywhere else. The public tile servers have usage policies, so a real deployment should host its own tiles.

The People page ranks repeat offenders first and shows linked networks, shared phones and shared vehicles. A person's page lists every case linked to them in date order, who they were accused with, and why each linked person is linked.

## Law assistant

`sample_data/library/` holds the AP Excise Act 1968, AP Prohibition Act 1995, NDPS Act 1985 and G.O.s Ms 210/2024, 276/2025, 387/2026, 388/2026 and 580/2026, with `library.json` as the catalog. Load them once (a rerun replaces the passages):

```bash
python -m app.library.load
```

Each PDF is split at its sections, rules or paragraphs, skipping the contents list and amendment footnotes. Search is one PostgreSQL query: the full-text GIN index finds candidates, BM25 ranks them (heading words count three times), and a named section ("section 8-B", "rule 29") or document ("G.O. 276", "NDPS") lifts the score. It takes 5 to 100 ms and calls no model. With `LLM_PROVIDER=sarvam` the model writes the answer from the top five sections only, and any citation that points nowhere is removed. Telugu questions are turned into English search words first. In mock mode the answer quotes the best-matching sentences. Every answer lists its sources with a link to the PDF page. The NDPS PDF is a poor scan, so some of its passages are cited by page instead of section.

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

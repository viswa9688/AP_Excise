# u-FIR architecture

This repository is the AP Excise unified FIR prototype. The sections below describe what is built.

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

There is no separate queue. Do not add Celery or Redis for this. OCR and the language model are chosen separately by environment. An empty or unrecognised `OCR_PROVIDER` or `LLM_PROVIDER` uses `mock`, and the upload screen says which setting was missing or unrecognised. `mock` returns canned text and never calls the network. `OCR_PROVIDER=sarvam` calls Sarvam Document AI digitise (not the schema Extract job) with the standard library HTTP client. `LLM_PROVIDER=sarvam` calls Sarvam chat to fill FIR fields. The key, base URL, and model name come from the environment. `SARVAM_OCR_MODEL` is a label on the document page. Digitise does not accept a model field, and `sarvam-vision` is rejected if it is sent.

Sarvam Document AI docs (read 10 October 2026) disagree with each other, and no live digitise call from this repo has confirmed which side the gateway follows. The digitise reference and the overview say the JSON includes blocks with text and a bounding box, and that the download ZIP has `metadata/page_NNN.json`. The results example only shows `documents[].pages[]` with `page_number` and an HTML or Markdown `content` string. This code stores boxes when either shape has them, and otherwise stores one span per page with a null box and says so on the document page. The overview says a 200 MB file limit and the FAQ says 50 MB; both are above the 15 MB upload cap. The rate-limit page says Document Intelligence is 10 requests per minute on every plan, while the overview says the limit varies by plan. Document digitisation is listed at ₹0.50 per page. Document extraction is ₹1 per page and is not called. Auth for this API is documented as `api-subscription-key`. The call sends that header, and on 401 or 403 retries once with the same key as `Authorization: Bearer`, then records which header was accepted. The key is not logged. `output_format=json` is sent on create even though the reference form-field list omits it. PDFs over 10 pages are split, because a single digitise job rejects more than 10 pages.

Sarvam's chat docs (read 10 October 2026) describe strict `json_schema` output and token counts on a non-streaming response: `prompt_tokens`, `completion_tokens`, and `total_tokens`, plus optional cached and reasoning counts. This code asks for that and still checks the JSON locally. The request sets `reasoning_effort` to null. With the default effort, `sarvam-105b` spends the token budget on reasoning and returns no message text. A live call returns schema-shaped JSON when reasoning is off. The published price is not confirmed here. The pricing page lists ₹15 / ₹5 / ₹60 per million tokens (input / cached input / output) for `sarvam-105b`. The 18 August 2026 changelog lists ₹29.28 / ₹10.98 / ₹73.20.

Officer review keeps a separate `field_corrections` log. The extract step is not rewritten. `GET /documents/{id}/reviewed-record` merges that log onto the latest done extract step. Once review has started, retry is refused so a new extract cannot move those paths onto a different person.

Marking a document reviewed starts resolution for that document only, after the review row is committed. A process-local lock keeps one document in that job at a time. The resolver reads the reviewed record, not the raw model output. Each accused row becomes an appearance. `RESOLUTION_AUTOLINK` defaults to false, so a possible match waits for a person to confirm it. Reopening a review marks that document's appearances provisional; the next reviewed copy supersedes them. People outside an officer's districts are a count and a district name. Audit rows store ids, scores, and reason codes.

## Case overview

`GET /cases/{case_id}` returns one screen. A case outside the caller's districts is 404. The page translates keys; the payload has no English sentences.

Reviewed documents contribute facts through `reviewed_record` current values. Documents that are `open` or `in_review`, or that have no reviewed record, are listed with `included: false` and are left out of facts. `included_count` and `excluded_count` say how many of each.

Single-value fields keep every distinct current value and set `needs_attention` when two values disagree. The typed case FIR is included beside a reviewed document FIR when they differ. Lists combine vehicles by registration, people by active `person_id`, and seizures by item, quantity, and unit. Quantities are not added. The same item with a different quantity stays two rows, and each row lists the other document ids in `possible_duplicate`.

`timeline` is an ordered list of parseable reviewed dates and system events. `missing_dates` names `offence_at` or `registered_at` when no reviewed value was found. A seizure date is not listed, because extraction has no field for it. `linked_cases.cases` are other visible cases for the same person. `linked_cases.hidden` is a count and district names only.

Creating a case in a district the caller cannot use is 403. Listing or opening a case in a hidden district is 404. Attaching a document checks the case and the document for visibility first (404), then that they share a district (400 `district_mismatch`). A document in review needs `confirm: true` (409 `review_in_progress` otherwise). An officer cannot set status to `closed` (403). A supervisor or admin can. An officer can set a closed case back to another status. Audit detail for these actions stores ids and the status change only.

## Case summary

`POST /cases/{case_id}/summary` writes one new draft. It calls the overview and does not read OCR text, extract output, or unreviewed documents. Linked cases are left out of the prompt. Each fact gets a stable id. The model returns English sentences with those ids. `LLM_PROVIDER` empty or unknown uses fixed templates and says so. `sarvam` uses the same chat client as extraction, including `reasoning_effort` null and strict `json_schema`, with one repair. Empty model text does not store a row and returns `summary_failed`.

Our code then drops a sentence whose fact ids are missing, whose numbers, dates, registrations, or name-like words are not in the cited facts, or which uses guilt or advice language. Name-like words are capitalised Latin words and Telugu letter runs, apart from `The`, `FIR`, and `Excise`. A missing date is not a disagreement: a sentence that says the documents disagree about an absent date is dropped. The fixed sentence names that date in plain words and says it is not recorded. One excluded document is named in the singular. A count of zero is left unsaid. A person sentence names the accused and does not call two names a disagreement. Someone waiting in the match queue is described as awaiting match review. Phone numbers and addresses stay off the summary sentences. If a conflict, the excluded-document count, a missing date, or a possible-duplicate seizure is still unsaid, a fixed sentence is added and checked the same way. Dropped sentences are counted.

Telugu is a second chat call on the kept English sentences. A Telugu sentence whose digit runs differ from the English sentence is hidden. Citations always refer to the English claim.

The row stores the fact pack, its hash, the claims, the dropped claims, the prompt, and the model output. Audit detail stores ids, provider, model, prompt version, token counts, and duration. An officer can generate and flag a sentence. A supervisor or admin approves or rejects that exact row. A later change to the fact pack marks the row out of date. Approval does not carry over to a new draft.

## Suggested sections

`POST /cases/{case_id}/sections` reads the same overview fact pack as the summary. It does not read OCR text, extract output, or unreviewed documents. Linked cases stay out of the pack. Search compares seizure words (including quantity and unit), the place of offence, and section numbers already on the case with each provision. An admin synonym counts as the case word it expands. The top three provisions with two or more case terms are offered first. Up to three more provisions that match on exactly one case term are offered as well, including a section already written on the case when it has fewer than two lexical hits. One-term suggestions are tagged and the case page shows them under weaker matches, including when the element check would otherwise call them strong or partial. Confidence stays based on elements. Those provisions are ranked by how many case terms match. There is no embeddings call. Sarvam's public API index, read on 10 October 2026, lists speech, translation, chat, and document intelligence, and no embeddings endpoint.

An Act whose commencement is after the offence date, or whose repeal is on or before that date, is left out. A missing offence date keeps every loaded Act and adds the notice `act_undetermined`. Two Acts that both cover the date are both kept, with `act_choice`. Zero hits store an empty set and do not call the model. No loaded corpus returns `no_statutes` and stores nothing.

The wording on screen is the stored provision body. The model's passage is discarded. A suggestion whose act and section are not in that corpus is dropped. The same fact checks used for summaries apply to the reason and to elements marked shown, plus arrest and charge wording in the reason and considerations. An element marked shown with no fact ids is rewritten to unclear. Confidence is computed from those element states. Telugu translates the reason, element labels, and considerations only. Statute text is not translated. A digit-run mismatch hides that translation. Mock mode does not translate.

Anyone who can see the case can generate and decide. A decision is `accept`, `reject`, or `needs_legal_advice`, stored append-only against that suggestion, set, corpus, and fact-pack hash. Accept does not change the reviewed record or the case sections. A decision on a stale set returns 409 `out_of_date`. Accepted sections stay on the case after the facts or the corpus change, marked for a re-check. Similar past cases match a shared seizure item and an accepted section. Cases outside the caller's districts contribute a count and district names only.

Statute text is loaded by an admin with `python -m app.statutes.load`. Each load is a new corpus. `python -m app.statutes.draft` writes a PDF extract beside the file and does not insert a corpus. `GET /statutes` is admin-only. Audit detail for generate, decide, failure, and load stores ids and counts, not statute text, reasons, or case sentences.

## Person network

`GET /people/{person_id}/history` and `GET /people/{person_id}/network` read active appearances on reviewed documents. Provisional, superseded, and unreviewed documents add nothing. A person with no appearance in a district the caller can access is 404, including when that person exists only in another district. Opening the network writes `people.network_open` with the person id and depth only.

The neighbourhood is two hops by default: the person, a phone or vehicle, then another person. Each of those people's visible cases is attached and does not use a hop. Phones match on the last 10 digits after a leading 91 or 0 is dropped. Vehicles match with spaces and letter case removed. An open possible-match pair is one dashed link. A phone or vehicle they also share is not drawn between them, and that pair is left out of the connection count. A phone or vehicle used by five or more visible people stays on the picture, labelled widely shared, until the caller expands it. Hidden-district people are not counted toward that label. A co-user the caller cannot see is never a node. The visible person carries a count and district names only, and the shared number is omitted when every other user is hidden. The response keeps the nearest nodes first, up to `GRAPH_NODE_CAP`, and says how many connections were left out.

The picture is Cytoscape in the browser, breadth-first from the focus person. The same facts are listed as text under the picture. The Graph page, with no person selected, links to People.

`python -m app.resolve.load` also loads `sample_data/resolution/network.json` when `APP_ENV=dev`. That file does not change the resolution ground truth. Shared phones that the sample treats as different people are rejected in the queue. One pair stays queued.

Indexes `appearances(status, person_id)` and `documents(case_id)` are migration `0008_graph_indexes`. There is no graph table.

## Chargesheet and case diary

A draft reads the case overview and the officer’s accepted sections. It does not read raw OCR, raw model output, unreviewed document bodies, or linked cases. `fact_pack()` is unchanged. The draft stores that pack plus particulars such as father’s name, age, address, and phone. The narrative is checked only against the pack, with the same verifier as the summary.

Templates are JSON files in `templates/chargesheet/` and `templates/diary/`. They are not an official department format. Every draft and every export says the format is to be confirmed and names the template version. Statute wording is copied from the stored provision the officer accepted. Conclusion, prayer, charge decision, and witnesses stay blank.

Versions are append-only rows in `case_drafts` (migration `0009_drafts`). An edit, a diary entry, a regenerate, and a reopen each add a version. Approval marks that one version. An officer cannot approve. A later edit leaves the approved row in place. When the fact list, the accepted sections, or the template version no longer match the stored hash, the version is shown as out of date. Regenerating keeps officer-written and officer-edited blocks and marks them when a cited fact changed.

Word and PDF files are built in the request and not stored. The banner says DRAFT unless that version is approved, OUT OF DATE when the hash no longer matches, and the template version. An officer-edited block is followed by “edited by the officer, not machine-checked”. The PDF embeds Noto Sans and Noto Sans Telugu. The Word file names those fonts. Audit rows for drafts store ids, version, kind, and format only.

## Home

`GET /dashboard` is read-only. It is not audited. Waiting documents are finished and still `open` or `in_review`. Case counts and the people-queue length use the same district scope as those lists. Recent activity is the latest eight uploads and completed reviews, filenames only. See `docs/design.md` for the production note on filenames.

## Login limits

Login attempts are counted in memory for the current API process, per IP address and per email. The limits reset when the process restarts and are not shared across multiple processes.

## Production

`APP_ENV=production` refuses to start when `JWT_SECRET` is empty or still `dev-only-change-me`. The demo seed script runs only when `APP_ENV=dev`.

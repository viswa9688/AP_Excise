# Practice FIRs

Twelve fictional excise FIRs for the offline document pipeline. They are not real cases and not real people.

`generate_firs.py` draws each page from the ground-truth fields, then writes:

- `firs/*.pdf` and `firs/*.jpg` — the pages an officer uploads
- `firs/*.json` — the ground truth for that page
- `catalog.json` — the canned OCR text and canned extraction the mock providers return

The mock text is deliberately worse than the ground truth: a misspelled name, a dropped phone, a wrong quantity, a blank that the mock fills in, or a page so damaged that only the FIR number survives. Do not treat `catalog.json` as the answer key.

`evaluate_extraction.py` scores extraction against the ground-truth JSON. It runs only when `LLM_PROVIDER=sarvam` and `SARVAM_API_KEY` is set, and it reads only `sample_data/firs/`. It waits at least two seconds between chat requests and, on HTTP 429, waits 5, then 15, then 45 seconds. A sample that is still refused is marked rate limited and is not scored as a miss. Mode B uses the OCR text already in `catalog.json`. That script does not call vision. From the repo root, with the API environment active:

```bash
cd api && source .venv/bin/activate && python ../sample_data/evaluate_extraction.py
```

`evaluate_ocr.py` sends each file in `sample_data/firs/` to Sarvam Document AI digitise. It runs only when `OCR_PROVIDER=sarvam` and `SARVAM_API_KEY` is set. Otherwise it writes no report and makes no network call. It waits at least six seconds between HTTP calls. English files send `en-IN`, Telugu files send `te-IN`, and mixed files omit language. A sample that is still rate limited is labeled rate limited and is not scored as a miss. The report is `sample_data/reports/ocr.md`.

```bash
cd api && source .venv/bin/activate && python ../sample_data/evaluate_ocr.py
```

## How the pages were made

Printed text uses Noto Sans and Noto Sans Telugu. The script downloads those fonts into `sample_data/fonts/` on the first run. That folder is not part of the app.

This machine has no Telugu handwriting font, and Noto Sans Telugu is a print font. The pages are degraded prints, not handwriting. A phone photo of a handwritten Telugu FIR would be harder than these files.

The photo samples add, on top of one another where the story asks for it:

- a few degrees of rotation
- a perspective warp, so the page is a skewed quadrilateral
- a soft shadow that darkens one corner
- speckle noise
- a red EXCISE stamp over the accused line
- JPEG compression, including two very poor scans saved at a low quality

Regenerate from the repo root:

```bash
api/.venv/bin/pip install -e "./api[samples]"
api/.venv/bin/python sample_data/generate_firs.py
```

The first run needs a network connection to fetch the fonts. After that, generation stays on this machine.

## The twelve files

| File | Language | What is messy |
| --- | --- | --- |
| `01-english-vsp.pdf` | English | Name spelled Ramessh; phone unreadable to the mock |
| `02-telugu-gnt.pdf` | Telugu | Name run together; seizure unit missed |
| `03-mixed-vsp.pdf` | Mixed | Alias line missed |
| `04-english-warp-gnt.jpg` | English | Warp, shadow, rotation, JPEG; vehicle number misread |
| `05-telugu-shadow-vsp.jpg` | Telugu | Shadow, noise, JPEG; 1.5 kg read as 15 |
| `06-mixed-stamp-gnt.jpg` | Mixed | Stamp over the name, warp, JPEG |
| `07-english-aliases-vsp.pdf` | English | One of two aliases smudged |
| `08-telugu-missing-gnt.pdf` | Telugu | No phone and no vehicle; mock also drops the age |
| `09-mixed-missing-sections-vsp.jpg` | Mixed | Sections blank on the page; mock invents one |
| `10-english-noise-gnt.jpg` | English | Heavy blur, noise, warp, shadow, low-quality JPEG |
| `11-telugu-poor-vsp.jpg` | Telugu | The poorest scan; stamp, blur, noise, JPEG |
| `12-english-missing-date-gnt.pdf` | English | Date and station blank; mock also drops the vehicle |

## Resolution samples

`resolution/ground_truth.json` is a separate fictional set of about fifteen people, each in two to four case appearances. It is not the twelve practice FIRs, and those twelve files are not expected to collapse into one person. About one third of the resolution cases are marked `holdout` in that file. The weights were not adjusted from the holdout scores.

`evaluate_resolution.py` scores that file on this computer. It does not use Postgres or an external service. The report is `reports/resolution.md`, with a seen block and a holdout block. A queue item is not counted as a merge.

```bash
cd api && source .venv/bin/activate && python ../sample_data/evaluate_resolution.py
```

To show the same people in the app, seed the demo users, then load the file. This runs only when `APP_ENV=dev`. With `RESOLUTION_AUTOLINK` left false, the matches wait on the review queue. Set it to true before loading if each fictional person should appear as one card.

```bash
cd api && source .venv/bin/activate && python -m app.seed && python -m app.resolve.load
```

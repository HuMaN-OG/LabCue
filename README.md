# LabCue

**Intelligent Accessibility and Audio Description Engine for Software Tutorials**

Making visual knowledge accessible to everyone. Developed for Microsoft AI-901 Azure AI Fundamentals. Local-first engineering preview; not an accessibility certification or a production SaaS.

LabCue finds persistent visual changes in software recordings, extracts visible text, compares nearby speech, proposes reviewable descriptions and fits measured narration into protected audio gaps. It retains evidence, human review decisions, exports and provider provenance.

## Try it locally (₹0 cloud spend)

**Docker Desktop (recommended for Windows):** double-click `Start-LabCue.cmd`, or run:

```sh
docker build -t labcue-local .
docker run --rm -p 127.0.0.1:8000:8000 -v labcue-data:/app/data labcue-local
```

Open http://127.0.0.1:8000. Click **Open example** or upload `demo/source.mp4` to test actual analysis (the worked example has authored cues, not live AI results). Stop with Ctrl+C. The named volume retains projects.

**Native installation:** Python 3.12, FFmpeg/FFprobe, Tesseract English, FFmpeg with libflite and PocketSphinx support (or espeak-ng and an already-downloaded faster-whisper model). `Start-LabCue.ps1` creates a venv and checks the executables. On Debian/Ubuntu:

```sh
sudo apt-get install ffmpeg tesseract-ocr tesseract-ocr-eng pocketsphinx-en-us espeak-ng
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Optional better offline ASR: install `faster-whisper` on a supported Python version, download a compatible CTranslate2 model separately (e.g. tiny.en/base.en), and point `LABCUE_WHISPER_MODEL` to the local directory. LabCue does not download models implicitly. FFmpeg PocketSphinx is the tested fallback; if neither engine is installed, speech recognition is marked unavailable and you can still review visual evidence. The Docker and Windows setup commands have not been executed on a clean machine in this environment.

## Workflow

1. Open a video. Choose local providers (default) or configure approved Azure F0 providers.
2. Inspect timestamped speech, before/after evidence, OCR text, and the heuristic classification.
3. Edit, approve or reject cues. Save the review, reopen it later, or generate the described video.
4. Compare original and rendered playback. Download MP4, VTT, SRT, written transcript, JSON, CSV, HTML.
5. Delete projects from the history. Local metadata lives in `data/` (SQLite catalog plus atomic JSON records); media lives outside the database. Exports persist. Cloud response cache is cleared on deletion; remote providers may retain submitted data under their own policies.

## Architecture

```mermaid
flowchart TD
 A[MP4 or MOV] --> B[FFprobe validation and FFmpeg normalization]
 B --> C[Audio activity and speech recognition]
 B --> D[OpenCV frame change and persistence]
 D --> E[Before / after evidence and OCR]
 C --> F[Lexical redundancy classification]
 E --> F
 F --> G[Evidence templates and human review]
 G --> H[Local or Azure neural TTS]
 H --> I[Weighted narration scheduling]
 C --> I
 I --> J[FFmpeg mixing and exports]
 G --> K[SQLite catalog and local project JSON]
 J --> K
```

| Module | Responsibility |
| --- | --- |
| `app.py` | FastAPI routes, provider choice, validation and review |
| `media.py` | FFprobe/FFmpeg preparation, protected audio, legacy frame baseline, synthesis and mixing |
| `engine.py` | Regional differences, approximate structural similarity, persistence, Tesseract OCR, offline ASR, lexical classification and coverage |
| `timeline.py` | Greedy baseline and Pareto-frontier weighted scheduling with measured audio durations |
| `azure_services.py`, `vision.py`, `cloud_guard.py` | Real REST adapters, explicit opt-in, durable monthly reservations and response cache |
| `storage.py`, `exports.py` | Persistent catalog, records and exports |
| `web/` | Responsive accessible review workspace, keyboard controls and status announcements |

The detector samples at 4 Hz, uses a change mask and global approximate SSIM, accepts persistent transitions, and extracts OCR on candidate frames. It does not identify actual input actions or user intent. The scheduler considers the original audible spans and transcript, 250 ms safety padding, 8-second max start lag and measured speech length, maximizing event importance with a small delay penalty. Text-only cues are retained. The original duration is preserved in standard mode. Coverage is a heuristic weighted count of detected events, not a formal accessibility measure.

## Azure and costs

Read [Azure setup and safety](docs/AZURE.md) before enabling cloud providers. All cloud requests are off by default. No infrastructure is provisioned. Azure Speech recognition and synthesis are independent; optional Azure Vision Read is legacy and not required. Foundry inference is opt-in and potentially metered; keep it off if you have no confirmed allowance. No Azure live calls were made in the development environment; mock tests are separate.

## Tests and evaluation

```sh
python -m pytest -q
node --check web/app.js
python benchmark/run.py
```

The test run in this development environment passed **16 tests**, including the original seven. Actual MP4 upload, OCR/ASR, review, render, seven exports, duration/stream probing, project reload and deletion were tested. The benchmark script generates ten synthetic clips; full run was not verified during this session. See [delivery report](docs/DELIVERY.md) for the measured evidence and known gaps. Optional browser smoke: `pip install playwright`, `playwright install chromium`, then `python tools/browser_smoke.py` (not verified to completion). CI is configured but not claimed to have passed remotely.

## API

Open `/docs` for FastAPI OpenAPI documentation. `POST /api/offline` takes raw video bytes. `POST /api/hybrid?stt=local&tts=azure&ocr=local` allows independent providers. `GET /api/projects` lists projects. `PUT /api/projects/{job}/review` accepts cue IDs, text and review status. `POST /api/{job}/render` accepts approved cue IDs and text. `GET /api/{job}/exports/{version}/{name}` downloads generated artifacts. `DELETE /api/projects/{job}` deletes the project. Legacy `/api/review` and `/api/analyze` remain for manual and advanced compatibility respectively.

See [AI-901 mapping](AI901_MAPPING.md), [responsible AI and security](docs/RESPONSIBLE_AI.md), [interview notes](docs/INTERVIEW.md), and [changelog](CHANGELOG.md). Licensed under MIT (source code); third-party packages and models retain their own licenses.

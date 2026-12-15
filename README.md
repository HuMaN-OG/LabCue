<div align="center">
  <img src="frontend/public/favicon.svg" alt="LabCue logo" width="64" height="64" />
  <h1>LabCue</h1>
  <p><strong>Make every visual moment accessible.</strong></p>
  <p>AI-powered video accessibility and audio description studio for educational tutorials.<br/>Local-first engineering project aligned with Microsoft Azure AI Fundamentals (AI-901) · Developed by Bhuvan Batra</p>
</div>

---

## Overview

Educational screen-capture tutorials frequently rely on unstated visual transitions—clicking filters, opening menus, editing code, or showing confirmation banners—while the instructor says *"click here"* or *"you can see the output"*. Blind and low-vision learners miss critical context when captions only transcribe spoken audio.

**LabCue** detects persistent visual changes in tutorial videos, extracts newly appearing on-screen text, compares nearby instructor speech to identify unexplained transitions, lets human reviewers edit or author concise descriptions with before/after evidence, measures synthesized narration, and schedules it between detected speech intervals. Descriptions that do not fit remain available as text.

> LabCue is a single-user, local AI-901 project. Reviewers make the final decisions. Coverage estimates reflect the importance of detected events and cannot establish accessibility compliance.

![LabCue Landing Page](docs/screenshots/01-landing-dark.png)

## Try a review

1. Start LabCue using the [local setup](#local-setup) and select **Try Worked Example**. The 24-second [synthetic tutorial](demo/source.mp4) comes with authored cues. To run detection from scratch, choose **Import Video** and upload the same file in offline mode.
2. At 00:04, compare the table before and after filtering. Expand **Instructor Transcript**, select a time to seek, and correct the words in a segment. Its timing stays fixed.
3. Edit the description, preview the voice and approve the cue. For a missed change, pause the video and select **Add Cue**. Save the review and choose **Generate Video**.
4. Switch to **With Descriptions**. Listen for speech conflicts and compare the corrected text in the exported captions and transcript. Reopen the project from **Projects** to continue later.

[![Desktop studio with a reviewed transcript, paired frames and waveform timeline](docs/screenshots/11-review-transcript.png)](docs/screenshots/11-review-transcript.png)

[Phone layout](docs/screenshots/12-studio-mobile.png) · [Review API, verification and handoff](docs/HANDOFF.md) · [Local deployment model](docs/DEPLOYMENT.md)

## Key Features

- **Landing Showcase & Worked Example**: Interactive before/after demonstration and one-click worked example (`demo/source.mp4`).
- **Project Library**: Persistent SQLite catalog (`catalog.sqlite3`) + atomic `project.json` records with search, sort, status filtering, thumbnails, rename, duplicate, and confirmed deletion.
- **Background Import & Pipeline Tracking**: Drag-and-drop MP4/MOV upload (up to 200 MiB / 300s configurable) with real upload progress and 7-stage backend job tracking + cancellation.
- **Synchronized Studio Editor**:
  - Original vs. Described video switching, speed (`0.75x`–`2x`), volume, captions toggle, and editable instructor transcript with clickable timestamps. The studio checks project revisions and keeps a draft open when saving fails.
  - Real multi-track timeline rendered from actual extracted video frames (`strip-*.jpg`), RMS audio waveform (`waveform.json`), speech/busy spans, and interactive cue markers (drag or keyboard `ArrowLeft`/`ArrowRight`).
  - Right-hand Cue Inspector with split/toggle Before & After evidence, explainable detector metrics (`changed_fraction`, `SSIM`, OCR diff, lexical alignment), manual cue creation, single-cue TTS preview, and human-edit protection on regeneration.
- **Azure AI Services & Cloud Guard**: Dedicated dashboard for Azure Speech-to-Text, Azure Neural Text-to-Speech (SSML voices + speaking rate), optional Azure Vision Read, and batched Microsoft Foundry GPT-Vision—all opt-in with durable monthly SQLite quota reservations and response caching.
- **Export Centre (8 Genuine Artifacts)**: Accessible MP4 (`described.mp4`), standalone audio description track (`description-track.wav`), WebVTT (`captions.vtt`), SRT (`captions.srt`), written transcript (`transcript.txt`), formula-safe CSV (`events.csv`), review JSON (`review.json`), and escaped HTML report (`report.html`).
- **Evaluation Dashboard**: Reproducible synthetic benchmarks comparing baseline 1 Hz thumbnail diffs against the 4 Hz regional/SSIM/persistence detector and Pareto-frontier scheduler.

| Studio Workspace | Export Centre |
| --- | --- |
| ![LabCue Studio Workspace](docs/screenshots/04-studio-described.png) | ![LabCue Export Centre](docs/screenshots/05-exports.png) |

| Azure AI Dashboard | Evaluation Insights |
| --- | --- |
| ![Azure AI Dashboard](docs/screenshots/07-azure.png) | ![Evaluation Insights](docs/screenshots/08-evaluation.png) |

## Architecture & AI Processing Pipeline

```mermaid
flowchart TD
  A[MP4 / MOV Upload] --> B[FFprobe Validation & 720p FFmpeg Normalization]
  B --> C[Waveform Peaks & Silencedetect Busy Spans]
  B --> D[OpenCV 4 Hz Regional Delta + Approx SSIM + Persistence]
  C --> E[Offline ASR: Faster-Whisper / PocketSphinx OR Azure Speech STT]
  D --> F[Before/After Frames & OCR: Tesseract OR Azure Vision]
  E --> G[Lexical Redundancy Classification & Explainable Evidence]
  F --> G
  G --> H[Human-in-the-Loop Studio Review & Manual Authoring]
  H --> I[TTS Synthesis: flite/espeak-ng OR Azure Neural SSML]
  I --> J[Pareto-Frontier Weighted Scheduler - Zero Overlap Check]
  C --> J
  J --> K[FFmpeg Mixing & 8 Export Artifacts]
  H --> L[SQLite WAL Catalog + Atomic JSON Records]
  K --> L
```

### Azure Integration Architecture

```mermaid
flowchart LR
  UI[LabCue Studio UI] --> API[FastAPI Backend]
  API --> Guard[Cloud Guard: Consent + Monthly SQLite Quotas + SHA-256 Cache]
  Guard -->|Opt-in Speech STT| STT[Azure Speech REST v1]
  Guard -->|Opt-in Neural TTS + SSML Rate| TTS[Azure Speech TTS REST v1]
  Guard -->|Opt-in Legacy OCR| OCR[Azure Vision 4.0 Read]
  Guard -->|Opt-in Batched <=8 Images| Foundry[Microsoft Foundry / Azure OpenAI v1]
```

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic, httpx, SQLite (WAL mode)
- **Media & Computer Vision**: FFmpeg, FFprobe, OpenCV (`opencv-python-headless`), NumPy, Pillow, Tesseract OCR, FFmpeg PocketSphinx / optional local `faster-whisper`, `flite` / `espeak-ng`
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Lucide SVG Icons, offline-bundled `@fontsource/manrope` & `@fontsource/jetbrains-mono`
- **Cloud (Opt-in)**: Azure AI Speech (STT & SSML TTS), Azure Vision 4.0 Read (legacy optional), Microsoft Foundry GPT-Vision REST v1
- **Testing & Packaging**: Pytest, Playwright + Chromium E2E, Multi-stage Docker & Docker Compose, GitHub Actions CI

## Local setup

### Windows (PowerShell or Double-Click)
Double-click `Start-LabCue.cmd`, or run:
```powershell
powershell -ExecutionPolicy Bypass -File Start-LabCue.ps1
```
> Note: On Windows systems where a zero-byte `C:\Windows\System32\docker` file shadows `docker.exe`, both `Start-LabCue.cmd` and `Start-LabCue.ps1` resolve `C:\Program Files\Docker\Docker\resources\bin\docker.exe` automatically.

### Docker Compose (All Platforms)
```sh
docker compose up --build
```
Open **`http://127.0.0.1:8000`**. Click **Try Worked Example** or upload `demo/source.mp4`. Data persists in the `labcue-data` Docker volume.

### Native Python Installation (Linux / macOS / Windows with FFmpeg + Tesseract)
```sh
# 1. Build frontend assets (Node 20+)
cd frontend && npm ci && npm run build && cd ..

# 2. Install system packages (Ubuntu/Debian example)
sudo apt-get install ffmpeg tesseract-ocr tesseract-ocr-eng pocketsphinx-en-us espeak-ng

# 3. Create venv & run backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

## Processing Modes & Azure Configuration

All cloud calls are **off by default** (`₹0` cloud spend). See [docs/AZURE.md](docs/AZURE.md) before enabling Azure services.

| Mode | Visual Detection | OCR | Speech-to-Text | Narration TTS |
| --- | --- | --- | --- | --- |
| **Local Offline (Default)** | OpenCV 4 Hz + SSIM | Local Tesseract | Local PocketSphinx / `faster-whisper` | Local `flite` / `espeak-ng` |
| **Hybrid** | OpenCV 4 Hz + SSIM | Tesseract or Azure Vision | Local or Azure Speech F0 | Local or Azure Neural SSML |
| **Azure-Assisted** | Legacy sampler + Foundry Vision | Multimodal Foundry | Azure Speech F0 | Azure Neural SSML |

Cloud use is optional. [Configure consent and provider settings](docs/AZURE.md) before attempting a live test. A successful voice-list or text-chat check alone cannot verify speech recognition, synthesis or image analysis.

For offline recognition, FFmpeg needs the `asr` filter and English PocketSphinx data. If system model discovery fails, point `LABCUE_POCKETSPHINX_MODEL` at the folder containing `en-us/mdef`, `cmudict-en-us.dict` and `en-us.lm.bin`. A Python PocketSphinx extension is unnecessary. Recognition times are approximate. Review all segments before exporting.

## Benchmarks & Test Verification

### Automated tests

The [integration record](docs/HANDOFF.md) covers 36 passing Python tests, a fresh upload, invalid-save recovery, eight downloaded files, mobile layouts and a five-minute synthetic export. The [earlier delivery report](docs/DELIVERY.md) records the 0.3.0 baseline. For a local check, run the following commands after installation.

```sh
python -m pytest -q
python -m pip install playwright
python -m playwright install chromium
python tools/browser_smoke.py --screenshots /tmp/labcue-shots
python tools/long_smoke.py
```

### Synthetic Benchmark (`python benchmark/run.py`)
The [recorded run](benchmark/results.json) evaluated 26 changes across **14 synthetic clips** in 35.93 seconds. It counted zero Azure requests. The matching tolerance was half a second. Timings vary by machine.

| Detector | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline (1 Hz thumbnail diff) | 17 | 1 | 9 | 0.944 | 0.654 | 0.773 |
| **Enhanced (4 Hz regional + SSIM + persistence)** | **24** | **0** | **2** | **1.000** | **0.923** | **0.960** |

> **Benchmark limitations**: Fixtures use clean synthetic renders without camera shake, compression artifacts, or independent human ground-truth annotations. Two subtle single-line/single-digit transitions (`programming tutorial`, `presentation slides`) fell below the 0.5% pixel-area threshold—illustrating why human cue authoring remains essential.

## Responsible AI, Accessibility & Security

- **Responsible AI**: See [docs/RESPONSIBLE_AI.md](docs/RESPONSIBLE_AI.md). Every cue surfaces detector provenance and uncertainty; human edits are protected from silent AI overwriting; heuristic coverage is never represented as accessibility certification.
- **Accessibility**: Semantic landmarks, skip link, high-contrast & reduced-motion toggles, focus-visible rings, live-region status updates, and keyboard shortcuts (`Space/K`, `J/L`, `[/]`, `A/R`, `C`, `Ctrl+S`, `Ctrl+Z`, timeline `ArrowLeft`/`ArrowRight`). Independent manual screen-reader/WCAG audit remains recommended before production distribution.
- **Security & Deployment**: Localhost binding, `TrustedHostMiddleware`, cross-site `Origin`/`Sec-Fetch-Site` blocking, 200 MiB / 300s media bounds, UUID workspace validation, allowlisted file paths, HTML/CSV escaping, and untrusted-text prompt delimiters. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) before cloud hosting.

## Documentation Index

- [Microsoft AI-901 Objective Mapping](AI901_MAPPING.md)
- [Azure Configuration & Cost Guard](docs/AZURE.md)
- [Responsible AI & Security](docs/RESPONSIBLE_AI.md)
- [Deployment Readiness Guide](docs/DEPLOYMENT.md)
- [Current review workflow and integration evidence](docs/HANDOFF.md)
- [0.3.0 delivery report](docs/DELIVERY.md)
- [Interview & Viva Guide](docs/INTERVIEW.md)
- [Changelog](CHANGELOG.md)

## License

Released under the [MIT License](LICENSE). Third-party packages and models retain their respective licenses.

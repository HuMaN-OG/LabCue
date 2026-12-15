# Studio 0.3.0 delivery report

This is the historical baseline through `b5016b3`. See the [review workflow handoff](HANDOFF.md) for the integrated changes and current verification.

## Verified Implementation & Test Runs
- **Backend & Integration Suite (`python -m pytest -v` inside `labcue-local` Docker image)**: **22 passed, 1 warning in 92.42s** across `tests/test_engine.py` (9 tests), `tests/test_project.py` (7 tests), and `tests/test_studio_features.py` (6 tests covering health, Azure overview defaults, waveform/strip extraction, cue CRUD, human-edit protection, real non-empty WAV preview, non-silent `description-track.wav`, rename/duplicate, XSS/CSV-injection/path-traversal/cross-site checks, batched Foundry & SSML prosody mocking, and async background analyze/render jobs).
- **Frontend Production Build (`cd frontend && npm run build`)**: `tsc -b && vite build` succeeded cleanly with offline-bundled fonts (`Manrope`, `JetBrains Mono`) and Lucide SVG icons in `web/`.
- **Playwright End-to-End & Responsive Checks (`tools/browser_smoke.py`)**: Passed against live `http://127.0.0.1:8000` Docker container across desktop (`1440×900`), tablet (`768×1024`), and mobile (`390×844`) with 0 console/page errors, 0 horizontal overflow, verified video playback, cue edit/save, TTS preview, described MP4 render, 8 export downloads, project library reopen, and fresh upload analysis.
- **Synthetic Benchmark (`benchmark/run.py`)**: 14 synthetic clips (`20.53s` wall time, `0` Azure calls): Baseline `F1 = 0.744` (`16 TP / 1 FP / 10 FN`), Enhanced `F1 = 0.960` (`24 TP / 0 FP / 2 FN`).

## Known Limitations & Unverified Items
- **Azure Live Calls**: No Azure credentials (`AZURE_SPEECH_KEY`, `AZURE_OPENAI_API_KEY`, `AZURE_VISION_KEY`, or authenticated `az` CLI) exist in this workspace, so live Azure endpoints are **NOT VERIFIED** here; all Azure tests used `httpx.MockTransport`.
- **Accessibility & Real-World Evaluation**: Automated DOM/landmark/contrast/keyboard checks passed, but formal manual WCAG 2.2 AA audit with screen-reader users and real-world lecture datasets remain pending.
- **Single-User Local Architecture**: Designed for localhost Docker/Python execution; public hosting requires an authenticating reverse proxy (see `docs/DEPLOYMENT.md`).

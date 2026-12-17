# Changelog

## Unreleased · Detect and review small changes

- Play from a cue in the selected video. In the longer copy, the times of existing descriptions include all earlier pauses.
- Hide incomplete extended downloads, check the captions against the saved review and allow local repair with the original narration. Retain the damaged files privately for recovery.
- Inspect persistent local changes in the cue editor. Search OCR, nearby speech and narration. Restore withheld suggestions for review.
- Compare both 4 Hz algorithms on identical video, review OCR failures and measure optional pause fitting separately.
- Keep the standard MP4 on the source clock. Offer paused playback and a separate longer download with retimed captions for missed descriptions.
- Cancel a running export between media steps. Compare the saved and decoded audio locally using [the verification tool](tools/verify_extended.py).
- Reject stale reanalysis, restore the previous record on failed catalog commits and report interrupted jobs without automatic retries.
- Scope probe results and cached data to active settings. Improve plain SRT text, upload diagnostics and media readiness.
- Add the [test record and next assignments](docs/HANDOFF.md).

## Merged in PR 2 · Review integrity

- Correct timed transcript text, protect pending edits and reject stale saves or renders in the studio.
- Retain authored decisions and frame evidence through reanalysis. Clean up project job history on deletion.
- Use sequential frame decoding and reuse OCR on identical frames within an analysis run.
- Check real downloads and narrow layouts. Distinguish offline voice output, cached results and live Azure probes.
- See the [test record and handoff](docs/HANDOFF.md).

## 0.3.0 — Studio Redesign, Async Jobs, Multi-Track Timeline & Evaluation Expansion
- **UI/UX Redesign**: Built React 19 + TypeScript + Vite + Tailwind CSS Studio (`frontend/`) bundled completely offline with local `Manrope` and `JetBrains Mono` fonts and Lucide SVG icons; includes Landing Page, Project Library, Drag-and-Drop Import, Studio Editor with Dark/Light/High-Contrast/Reduced-Motion themes, Export Centre, Azure AI Services Dashboard, Evaluation Insights, and Settings.
- **Synchronized Timeline**: Added real 480-bin RMS audio waveform (`waveform.json`), video strip frames (`strip-*.jpg`), speech intervals, clickable scrubbing, drag-and-drop and keyboard cue timestamp adjustment.
- **Backend Reliability & Human-in-the-Loop**: Added background async analyze/render jobs with cancellation (`POST /api/jobs/analyze`, `POST /api/{job}/render-async`), SQLite WAL mode, manual cue creation/deletion, single-cue audio preview with rate control, human-edit overwrite protection on regenerate, project rename/duplicate, `/api/health`, and standalone `description-track.wav` (8th export artifact).
- **Azure & Evaluation Fixes**: Added `.services.ai.azure.com` endpoint support, <=4-pair image batching for Foundry Vision, SSML `<prosody rate>` TTS, `/api/azure/overview` + `/api/azure/test` diagnostics, writable fallback for `benchmark/run.py`, portable fonts in `tools/build_demo.py`, 14-clip synthetic evaluation suite, and Windows `docker.exe` resolution in startup scripts.
- **Verification**: 22 passing pytest cases, Playwright E2E + responsive visual screenshots across desktop/tablet/mobile.

## 0.2.0 — Engineering Preview
- Persistent local projects and review decisions; seven export formats.
- Evidence-grounded local visual analysis, offline speech recognition and OCR.
- Weighted narration scheduler and protected-interval check.
- Independent cloud providers and opt-in quota/cache guard.

## 0.1.0 — Supplied Prototype
- Authored example, legacy scene sampling, manual review and Azure REST adapters.

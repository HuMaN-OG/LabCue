# Contributing to LabCue

Use [the shared workflow](AGENTS.md) and a focused branch. Include a reproducible synthetic fixture for media changes. Never publish keys, user uploads, private project records or raw provider responses.

## Local checks

Install the native prerequisites and Python dependencies in the [setup guide](README.md#local-setup). From the repository root, run the following commands in a shell with the virtual environment active.

```sh
cd frontend
npm ci
npm run typecheck
npm run build
cd ..
python -m pytest -q
python -m pip install playwright
python -m playwright install chromium
python tools/browser_smoke.py --screenshots /tmp/labcue-shots
git diff --check
```

When changing recognition, set `LABCUE_REQUIRE_ASR=yes` for the test run. Install the English model files first. When changing detection or scheduling, run `python benchmark/run.py` and `python tools/long_smoke.py`. Inspect benchmark changes before committing. Use a temporary screenshot directory during development to protect the documented baseline.

Describe which checks used real media, mock HTTP or live Azure in the pull request. Include a screenshot for visible UI changes. For new API fields, check older project records and document how existing clients behave.

## Check the shipped audio tools

The hosted Python runner can skip recognition when FFmpeg lacks usable ASR. Check the production image separately, without mounting any project data.

```sh
docker build -t labcue-local .
docker run --rm --network none labcue-local python tools/check_offline_export.py
```

This check uses the 24-second synthetic lesson and a disposable directory. It requires at least two timed phrases, generates one late description, removes its extended captions and recovers them. The review and eight original files must keep their digests. The decoded lesson and saved voice each need at least 0.90 waveform similarity on this fixed fixture. This is a regression check for audio placement. A listener still needs to assess the words and the cut.

## Reproducing the extended checks

Use a new virtual environment and the native prerequisites listed in the README. Install Playwright in that environment. Run the full upload suite and the optional accessibility pass against disposable projects.

```sh
python -m pip install playwright
python -m playwright install chromium
python tools/browser_smoke.py --screenshots /tmp/labcue-check
npm install --prefix /tmp/labcue-axe --no-save axe-core@4.14.1
python tools/browser_smoke.py --skip-upload --screenshots /tmp/labcue-axe-shots --axe /tmp/labcue-axe/node_modules/axe-core/axe.min.js
```

Use a trusted local axe bundle. The optional pass runs on the temporary loopback server. It checks eight views at five widths and three theme or viewport combinations. It also checks the extended controls before generation, after generation and during repair at five widths and scans them at 390 and 1440 px. The smoke test uses Enter to jump to an inserted line. Only the built-in disposable server test alters a synthetic caption file to exercise local recovery. A supplied `--url` skips that step. Also test keyboard navigation and review audio with a listener.

For the [evaluation protocol](docs/EVALUATION.md), keep the original fixtures and scoring code unchanged. Put new scenarios in a separate family. Save results outside the working tree with `LABCUE_BENCHMARK_OUT` while investigating. Report false alarms, misses and incomplete text even when the timing score improves.

For changes to the extended export, run `python benchmark/dense_export.py` and repeat with `--long`. Inspect the resulting durations, matching captions and decoded audio evidence. See [the protocol](docs/EVALUATION.md#extended-video) before interpreting results. Keep private project directories and real recordings out of Git.

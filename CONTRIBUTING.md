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

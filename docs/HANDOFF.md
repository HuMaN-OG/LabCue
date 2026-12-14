# LabCue review workflow · 15 December 2026

[Issue LC-01](https://github.com/HuMaN-OG/LabCue/issues/1) tracks this work. Codex owns `codex/labcue-review-studio`. The implementation is ready for review. Check the linked pull request for the current CI and merge state.

## Integration record

The initial repository at `0d687c3` had a README. Work started from the AI-901 engineering preview on an isolated branch. Six concurrent commits through `b5016b3` added the React studio, project tools, async jobs, eight exports, provider changes, documentation and CI. That implementation became the integration base. The merge at `0102baf` preserves both histories. The studio changes follow at `a41a460`.

| Work | Modules | Acceptance and result |
| --- | --- | --- |
| P0 · Review integrity | `app.py`, `storage.py`, `engine.py`, `exports.py` | Stale saves and render selections fail with 409. Unchanged saves retain exports. Reanalysis protects manual, edited, approved and rejected cues and their images. An interrupted analysis leaves the reviewed project intact. |
| P0 · Cloud and privacy | `azure_services.py`, `vision.py`, `cloud_guard.py`, `tools/check_azure.py`, `.env.example` | Offline imports reject cloud flags. Probe calls bypass the normal response cache. Metered POSTs cannot retry against one reservation. Project deletion removes matching job snapshots. Provider tests used mock HTTP. |
| P1 · Studio | `frontend/src` and built `web` assets | Correction, cue creation, invalid-save recovery, local voice preview, rendering, downloads and reopening passed in Chromium. See the [desktop](screenshots/11-review-transcript.png) and [phone](screenshots/12-studio-mobile.png) captures. |
| P1 · Reproducibility | `tests/test_review_integrity.py`, `tools/browser_smoke.py`, `tools/long_smoke.py`, `benchmark` | The checks below exercise real offline recognition, synthetic inputs, exported files and the browser. |

## Review API

Use the interactive API reference at [localhost /docs](http://127.0.0.1:8000/docs) while the server is running.

1. Read `GET /api/projects/{job}`. Store `revision`, `cues` and `phrases`. Older records start at revision zero.
2. Send `PUT /api/projects/{job}/review` with `revision` and `cues`. Each cue has `id`, `text`, `review_status` and optional `at` in seconds. To correct the instructor, include `transcript` as the entire ordered list of phrase strings. Keep segment count unchanged. The server preserves start and end times and marks corrected segments as edited.
3. Use the returned revision on cue creation, deletion and regeneration as `?revision=N`. Pass it in the JSON body of `POST /api/{job}/render-async` with the saved approved `id` and `text` pairs. Poll `GET /api/jobs/{job_id}`, then reload the project to obtain the export version and next revision.
4. On 409, preserve the draft and check whether another job is busy or the project changed. For a stale project, copy any edits, reopen it and reconcile with the latest review. On 422, fix the indicated field. The studio stops before rendering in either case.

The revision field remains optional for legacy API clients. Omitting it forgoes stale-write detection. The media slot is process-local. Run one server worker on a trusted machine. Deleting a project removes its matching job snapshots and clears the shared provider response cache. Duplicates and saved downloads are separate copies.

## Checks executed

The integrated run used Linux, Python 3.12.16, Node 24.24.0, headless Chromium, FFmpeg, Tesseract and English PocketSphinx model files. Azure consent was off. The baseline on `b5016b3` passed its 22 tests before integration.

| Check | Observed result |
| --- | --- |
| `LABCUE_REQUIRE_ASR=yes python -m pytest -q` | 36 passed in 80.43 s in a clean Python environment. One Starlette TestClient deprecation warning remains. |
| `npm ci`, `npm run typecheck` and `npm run build` in `frontend` | Installed and built successfully. The final production bundle is committed under `web`. |
| `python tools/browser_smoke.py --screenshots /tmp/labcue-shots` | Uploaded the synthetic MP4, added a cue with pending edits, rejected a blank transcript with 422 and zero render requests, corrected it, previewed local audio, rendered once, downloaded all eight files, checked caption and transcript text, and reopened the saved project. A separate `--skip-upload` run passed. |
| Responsive and accessibility checks | Studio widths 320, 390, 768, 1024 and 1440 px fit the content area. An external axe-core scan using WCAG 2.0/2.1 A and AA tags reported zero violations on the sampled desktop landing and studio screens in both themes and the dark 390 px studio. Manual screen-reader testing is outstanding. |
| `python benchmark/run.py` | 14 synthetic clips, 26 reference changes. Baseline 17 hits, one false alarm and nine misses. Enhanced detector 24 hits, zero false alarms and two misses. [Recorded metrics](../benchmark/results.json) include the half-second matching tolerance and 35.93 s wall time. |
| `python tools/long_smoke.py` | A repeated synthetic 300 s, 640×360 tutorial yielded 50 events and 38 recognized phrases. All 13 selected lines were narrated with zero overlap against protected intervals. FFprobe verified audio, video and duration. Local processing plus export took 71.05 s, excluding fixture generation. |
| `python -m pip check`, `pip-audit`, `npm audit`, `ruff check --select F` on application code, tools, benchmark and review tests, `git diff --check` | No broken dependencies or known advisories in the final 26 resolved Python packages or npm audit. Targeted lint and whitespace checks passed. These checks exclude operating system packages. |
| `python tools/check_azure.py --provider` with each of `speech`, `vision` and `foundry` separately | Local preflight identified missing credentials. No live inference, billing, resource creation or deployment was attempted. |

### Problems reproduced and resolved

- At 390 px the original sidebar left only 182 px for the studio. A collapsible drawer and stacked panels restored the full content width. Initial contrast checks flagged 21 desktop studio elements and three light-theme timeline labels. Rechecks passed on the sampled screens.
- An optional Python PocketSphinx 5.0.4 wheel used during setup triggered advisory `PYSEC-2026-3498`. A 5.1.1 wheel was unavailable for this test platform. We removed the extension and reran the final tests with only English model files from the 5.1.1 source distribution, selected by `LABCUE_POCKETSPHINX_MODEL`. The standard Linux setup uses system data.
- The baseline and integrated synthetic scores depend on fixture rendering and available fonts. Neither run evaluated transcription accuracy, description quality, comprehension or accessibility with learners.

## Next work in priority order

1. **Review and CI** · Independent reviewer. Inspect the diff against the newest `main`, check both CI jobs and try conflicting edits from two tabs. Docker and Windows launchers were unavailable for local testing here. Keep the single-user server on loopback.
2. **Live AI-901 evidence** · Resource owner with an approved budget. Follow [the provider guide](AZURE.md) using the demo only. Record a real speech transcript and nonempty synthesized WAV before claiming live Speech. Verify image input separately for any approved Foundry deployment. Keep secrets out of screenshots.
3. **Real evaluation** · Unassigned. Collect permissioned lectures and independently labelled visual changes. Include faint speech, accents and small code edits. Compare misses, incorrect narration and timing with human reviews and conduct a keyboard and screen-reader walkthrough.
4. **Shared hosting** · Unassigned and conditional on the need for a shared instance. Plan authentication, project isolation, retention, rate limits, durable jobs and persistence before exposing the service. See [deployment guidance](DEPLOYMENT.md).

# LabCue engineering handoff · 17 December 2026

Codex owns [LC-03](https://github.com/HuMaN-OG/LabCue/issues/7) on `codex/labcue-export-recovery` from [PR 6](https://github.com/HuMaN-OG/LabCue/pull/6) at `e25460f`. Use issue 7 for the final review commit and CI links. [LC-02](https://github.com/HuMaN-OG/LabCue/issues/3) tracks the earlier reviews. Antigravity owns independent Windows, Docker, Azure and recording checks.

## Current integration state

At pickup, main was still `d5a174d`. PR 4 at `9835cd8` and PR 5 at `64360a4` target main. PR 6 targets PR 5. All three CI runs passed. No new independent reviews or private recording results appeared on GitHub. Antigravity’s Windows commit `e1fd1e3` remains intact. Keep each review head fixed. After a base merges, verify ancestry and retarget its follow-up before a new review. The branch list reported no protection and the ruleset list was empty. The integration lacked access to the administrative protection endpoint.

### Export recovery and playback

On PR 6 a synthetic five-second project accepted a changed caption as a cached success. Removing the VTT hid the extended links but every retry failed because the damaged directory still existed.

- `84bff7d` verifies audio and video lengths, timing, captions and a checksum on newly generated videos. A fresh local build keeps the damaged files private and restores them if publication fails. A short source soundtrack can no longer be replaced with an arbitrarily long silent tail. See [the API contract](API.md#checking-and-repairing-a-copy) and [retention notes](../SECURITY.md#data-and-retention).
- `b8b2ad4` adds [timestamp playback](screenshots/16-narration-review.png) for each edition and [a repair action](screenshots/17-repair-export.png). Check the extended times of existing narration after an insertion as well as the inserted lines themselves.

| Local Linux check | Observed result |
| --- | --- |
| Python 3.12 with `LABCUE_REQUIRE_ASR=yes` | 80 passed in 92.05 s. One existing Starlette TestClient deprecation warning. |
| Frontend and dependencies | Clean npm install, typecheck, production build and `pip check` passed. The npm audit reported zero known vulnerabilities. |
| Chromium 158 and axe-core 4.14.1 | The disposable browser workflow passed upload, keyboard playback, eight standard and three extended downloads, reopen, simulated caption damage and local repair. 30 automated accessibility scans and 55 width checks passed. |
| Persistence | Four successive native Uvicorn processes reused the same temporary data. A missing VTT and abandoned staging directory were recovered on explicit retry. The review and eight standard files kept identical SHA-256 digests. The repaired version reopened and its inserted caption matched. |
| Dense synthetic speech | The standard mixes held 0/6 and 0/60. All 6 and 60 added captions matched at 40.542 and 465.417 s. Retained audio similarities were 0.999694 and 0.999688. Detection and scheduling algorithms were unchanged. |
| Azure | The local configuration checks for Speech, Vision and Foundry lacked settings. No live Azure calls or service deployment. |

The older files have no stored video checksum. Their metadata, captions and stream lengths can still be checked. The new digest cannot establish the authenticity of an untrusted folder. Manual listening and screen reader review remain open. The earlier real recording is still awaiting an independent repeat.

### Runtime verification

The hosted Python job skipped recognition on PRs 4, 5, 6 and the [first run of the recovery branch](https://github.com/HuMaN-OG/LabCue/actions/runs/50044023223). The [offline image check](../CONTRIBUTING.md#check-the-shipped-audio-tools) requires actual speech recognition, synthesis, decoding and caption recovery. A native Linux run recognized three phrases and restored the one inserted line. A separate run with a missing model failed as expected. See [issue 7](https://github.com/HuMaN-OG/LabCue/issues/7) for the latest image result. This check uses temporary files. Persistence across Docker Desktop restarts remains with Antigravity.

## Extended export follow-up

Codex worked in `codex/labcue-extended-export` from `64360a4` so the independently reviewable heads of [#4](https://github.com/HuMaN-OG/LabCue/pull/4) and [#5](https://github.com/HuMaN-OG/LabCue/pull/5) stay fixed. The follow-up targets the branch of #5. Check [issue 3](https://github.com/HuMaN-OG/LabCue/issues/3) for the final SHAs and CI links. Do not merge a follow-up into a head already under review.

| Commit | Scope |
| --- | --- |
| `526cfd6` | Optional asynchronous extended MP4, retimed WebVTT, versioned timing manifest and decoded frame, tone, concurrency and failure tests |
| `8a044bd` | Private local waveform checks and synthetic tests at 24 and 300 seconds |
| `7adbdec` | [Export Centre](screenshots/15-extended-copy.png) comparison and downloads, cancellation, serialized polling and browser checks |

The final Linux run passed 72 tests in 140.00 s with one existing Starlette TestClient deprecation warning. TypeScript, the frontend production build, `pip check` and the Chromium upload and download workflow passed. The browser checked 8 standard and 3 optional downloads, played the extended copy past the original end and reopened it. Automated checks passed 28 axe scans and 50 width checks across the existing views and two new export states. Manual screen reader and listener testing remain open.

The [extended video protocol](EVALUATION.md#extended-video) records two synthetic comparisons and a private verification command. All six inserted lines in the short case and 60 in the stress run matched their captions. The video grew from 24 to 40.542 s and from 300 to 465.417 s. Only the longer copy changes the duration. The earlier 0/6 real recording remains unverified on these heads. No new Azure or deployment evidence was supplied.

## Review and detection work in PR 5

[PR 2](https://github.com/HuMaN-OG/LabCue/pull/2) merged as `d5a174d`. The owner supplied Antigravity’s written PASS for `3b08b9b` with four non-blocking findings. It was recorded as a comment. There was no GitHub approval from Antigravity’s account. GitHub reported a clean merge and both CI jobs succeeded on [the reviewed commit](https://github.com/HuMaN-OG/LabCue/actions/runs/49410650310) and [the merge](https://github.com/HuMaN-OG/LabCue/actions/runs/49513002842). The pre-merge local run passed 36 tests in 72.58 s. See [prior evidence](PR2.md).

| Commit | Change |
| --- | --- |
| `e616fd8` | Reanalysis checks revisions. SRT keeps ordinary comparison signs and ampersands. Cloud checks distinguish missing settings and disabled consent. Server restart, lost workers, catalog failures and credential rotation are covered. |
| `16c6331` | Stable local strokes, row OCR, phrase-level lexical comparison and recoverable duplicate suggestions. The 14 original clips retain their marks and the matching rule. |
| `f9d32d4` | Optional measured pause fitting, MP4 counts and recoverable audio for approved lines outside the mix. |
| `3b8cfa8` | Failing health checks return 503. Malformed metadata produces a controlled error. Empty Vision sample output cannot receive a successful probe status. |
| `df9b723` | Cue search and zoom, uncertainty filtering, paused playback, editable workflow, mobile and diagnostic fixes. Includes rebuilt assets. |
| `ecf5e5f` | Reproducible accessibility scans, hash experiment and screenshots from a local browser. |

[Windows PR 4](https://github.com/HuMaN-OG/LabCue/pull/4) preserves Antigravity’s `e1fd1e3` on `fix/windows-launcher-port-and-health-wait`. Codex added `9835cd8` on `codex/labcue-launcher-readiness`. The [Linux CI run](https://github.com/HuMaN-OG/LabCue/actions/runs/49515126265) passed the backend/frontend suite with PowerShell stubs and Docker build. Native Windows launch and persistence tests on this follow-up are outstanding.

## Evidence on the PR 5 base

| Check | Observed locally |
| --- | --- |
| `LABCUE_REQUIRE_ASR=yes python -m pytest -q` | 67 passed in 88.35 s with one Starlette TestClient deprecation warning. The local recognizer used FFmpeg and English PocketSphinx data. |
| `npm run typecheck` and `npm run build` | Passed. Vite generated the checked-in production assets. |
| Chromium smoke | Passed. Actual upload, text search, editable transcript, failed save, capture, voice preview, MP4 playback, all eight downloads, reopen, empty file rejection, uploaded operator edit, evidence zoom and an automatic pause and resume. |
| axe-core 4.14.1 | 24 automated scans over eight views with no flagged violations in the selected WCAG 2.0 and 2.1 A/AA rules. Dark desktop, light desktop and dark mobile. No horizontal page or main-panel overflow at 320, 390, 768, 1024 and 1440 px, 40 checks. No manual screen-reader certification. |
| `python tools/long_smoke.py` | Repeated 300 s video, 50 expected transitions, 38 phrases, 13 of 13 selected lines narrated, zero detected overlap. Analysis and export took 49.23 s. |
| [Algorithm comparisons](EVALUATION.md) | Original F1 0.960 → 1.000. Additional 9/9 changes with no false alarms on six controls. OCR recovered 7/9 complete lines. The optional tempo fit placed 5/9 versus 3/9 windows. |
| Dependency checks | `pip check` passed. `pip-audit` scanned 26 installed Python pins. `npm audit` reported zero known vulnerabilities in the scanned tree. No advisory results guarantee future safety or cover every native tool. |
| [API example](API.md) | Passed against a temporary loopback server. One line selected and narrated, zero detected overlap. |
| Azure | Speech, Vision and Foundry preflights lacked settings. Mock HTTP tested the provider contracts. No resource was provisioned or live-verified. No deployment was made. |

## Independent evidence from the previous head only

Antigravity reported 36 passes with one warning in 75.73 s on Docker Linux hosted by Windows. Eight downloads, cancellation, conflicts, restart persistence and the five-minute run passed on `3b08b9b`. On four additional domain clips each of two expected changes was detected. Its 1 Hz result varied from the Linux run, while both 4 Hz runs recovered 24/26.

A separate 163.37 s, 1080p unlabelled software recording produced 11 detections, 11 nonempty OCR outputs, 53 audible spans and zero of six selected descriptions mixed into the MP4. Antigravity observed poor recognition and missing mathematical symbols. The real recording has not been re-evaluated on the proposed branches. These are observations, not an accuracy score.

## Next assignments

1. **Antigravity on Windows**. Test PR 4 against its base and report the exact SHA. Verify a conflicting port and a failed build leave the existing container intact. Exercise a custom port, stopped container, unhealthy response, startup timeout, both entry points and data persistence.
2. **Antigravity on Docker**. Rebuild the analysis branch. Run [the contribution checks](../CONTRIBUTING.md). Confirm the code comment, slide number, operator zoom and the two known OCR limitations. Repeat stale-tab reanalysis and an interrupted job.
3. **Antigravity on recordings**. Repeat the six-line recording with the same text, voice and selections. Compare fitting disabled and enabled. Check the local paused player, including skip, seek, replay and muted playback. Record mixed lines, player-only lines, missed cues and overlap against reviewed speech separately. On the extended branch, download the longer copy and its own VTT. Run the private verification command, listen at each hold and report duration, matching lines and any interrupted or repeated words. See [the protocol](EVALUATION.md).
4. **Azure owner**. Run the [non-network preflight](AZURE.md) first. Live calls require explicit consent and existing approved resources. Report only sanitized operation results. Leave paid services disabled without authorization.
5. **Antigravity on LC-03**. On a disposable synthetic copy, run the browser smoke test after a Docker restart. Check playback from the displayed times before and after holds. Confirm a damaged VTT hides all three extra downloads and a local rebuild restores them. Report any Windows file locking failures and the exact head on issue 7. Leave the private recording untouched.
6. **Codex**. Recheck remote heads, reviews, CI and branch rules. Resolve reproducible regressions in a focused commit. Keep the follow-up PRs pending independent review and merge authorization.

## Copyable prompts

**For Antigravity**

> Work only on HuMaN-OG/LabCue. Read AGENTS.md, issues 3 and 7 and the current handoff. Preserve local changes in separate worktrees. Test the issue 7 recovery branch on disposable synthetic data, then follow the independent Windows, Docker and recording checks above. Use docs/EVALUATION.md and tools/verify_extended.py locally. Report a PASS, FAIL or BLOCKED for each exact SHA, commands, aggregate results, sanitized defects and skipped checks. Keep recordings and project data private. Use only the non-network Azure preflight unless live calls have explicit consent and existing approved resources. Do not provision resources, merge or deploy.

**For Codex**

> Resume HuMaN-OG/LabCue only. Read AGENTS.md, issues 3 and 7, the open PRs, docs/HANDOFF.md and Antigravity’s newest per-SHA evidence. Verify the base and head relationships, CI and branch rules. Preserve all review heads. Prioritize new reproducible defects in speech, captions, recovery and stale data. Keep private trial results separate from synthetic evidence. Run the affected suites and update GitHub and this handoff. Leave admin metadata pending if unavailable. No merge of follow-ups, paid resources or public deployment without explicit authorization.

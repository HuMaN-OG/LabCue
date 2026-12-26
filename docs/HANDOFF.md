# LabCue engineering handoff · 26 December 2026

This update records the owner's Antigravity report supplied on 26 December. The test results below are owner-reported local QA, not tests executed by this documentation session. Private media, transcripts, sample slices and workstation paths are intentionally excluded. The remote GitHub state is checked separately from the local checkout report.

## Per-SHA independent QA

### PR #11 · `8e2858c43eecb93bb2b264317e0bf546e159ccc3`

**Private recording repeat — PASS as reported.** The same private 163.37 s recording and same six approved baseline selections were repeated on this exact head. Offline analysis reported 12 native cues (6/6 matched the baseline within ±0.5 s), 12/12 non-empty OCR outputs and 23 ASR phrases.

- Both standard and pause-fitted mixes narrated **0/6** approved missed descriptions; all six remained player-only. All six had a recorded `pause_sha256`; no overlap was detected.
- The extended copy inserted **6/6** holds, ran 195.542 s and contained 29 WebVTT cues. All eight standard exports remained unchanged.
- The updated offline verifier exited 0. It reported `captions_match=true`, six matching inserted captions, a signed output tail delta of **−8 samples** (0.33 ms at 24 kHz), retained-audio similarity 0.999977 and inserted-audio similarities 0.999889–0.999951.
- Antigravity reports listening to all six local transition windows: 0/6 clipped entries, 0 repeated words/captions, 0 clipped holds, and no abrupt entry/exit jumps. A timing observation remains: 1/6 cuts fell inside an audible span, adjacent to the next utterance's onset; the report says the opening syllable was retained. Caption matching was true, with maximum hold/cue error 0.0003 s. Treat this as listener-reported evidence, not an independently witnessed recording.
- Browser playback, keyboard seek, damaged-caption detection, rebuild, Docker restart persistence and unchanged standard-export digests passed. Temporary private files were deleted after the run.

**Windows locked-player repair — PASS as reported, with one environment limitation.** On native Windows, the publication unit suite passed 10/10. With an actual `vlc.exe` handle holding a synthetic MP4 open, the directory rename was denied as expected; publication selected a completed replacement through `.extended-active`, preserved the original file, and resolved the selected generation in a fresh Python process. A second locked repair updated the selector atomically. The bind-mounted Docker API repair also returned HTTP 200 and remained ready after container restart.

Full native Windows `extended._encode()` was **BLOCKED** because the host lacked OpenCV, Tesseract and an FFmpeg build with libx264, and external downloads were throttled. The Docker bind-mount path was exercised separately. Repeated locked repairs retained old and prior generation directories; automatic pruning of unreferenced generations remains a cleanup consideration.

### PR #10 · `c3c8193c734ccc60b59e1910f53d043b3c1df84a`

**Live launcher behavior — PASS as reported.** Both `Start-LabCue.ps1` and `Start-LabCue.cmd` exited non-zero with recovery guidance while Docker Desktop was stopped. With Docker running, the guards rejected an occupied port, a non-LabCue container and a wrong-mount container; a valid LabCue container was recognized and health-checked. The owner's disposable data volume, reported as 136 files, remained intact.

**Windows-host test harness — FAIL, separate from launcher behavior.** The owner's native Windows run reported 4 passed / 1 failed in `tests/test_launcher.py`. `test_stopped_docker_entry_points` inherited case variants such as `PROGRAMFILES` and `ProgramFiles` in the child environment, allowing the real Docker executable to be selected instead of the temporary stub. The earlier PR #10 GitHub Actions run was green, so that CI result did not expose this host-specific environment collision.

A focused follow-up, [PR #13](https://github.com/HuMaN-OG/LabCue/pull/13), now branches from the exact #10 head and changes only `tests/test_launcher.py`. It removes all case variants of `ProgramFiles` and `ProgramFiles(x86)` before installing the temporary values. At the time of this snapshot, no Actions run had yet appeared for the new head. CI and a rerun on the original affected Windows host are still required.

### PR #11 launcher comparison and synthetic checks

On #11, before the #9/#10 launcher fixes, the PowerShell entry point exposed an unhandled `NativeCommandError` when Docker Desktop was stopped, and the older launcher was observed removing a disposable non-LabCue container before detecting a port collision. The PR #10 guards prevented the latter in the live checks described above.

The owner also reports, separately from the private recording:
- `LABCUE_REQUIRE_ASR=yes python -m pytest -q`: **109 passed, 2 warnings** in 137.66 s, with no skipped tests.
- Network-disabled Docker runtime check: three phrases recognized, repair passed, captions matched, retained-audio similarity 0.999672 and inserted similarity 0.999927.
- Frontend typecheck/build and browser smoke passed. Accessibility tooling reported 24 axe scans and 40 viewport-width checks across 320–1440 px and light/dark themes. These are automated scans, not manual screen-reader certification.
- Narration hash tamper checks rejected equal-length swapped audio; corrupted captions/video metadata produced incomplete/missing-source states and rebuild remained possible.
- Azure preflight found the Speech region/key missing. No live Azure, Vision, Foundry or cloud call was made. No resource was provisioned or public deployment performed.

## Current limitations and next checks

1. **Standard-mix narration is still 0/6 on the private recording.** The six lines are available in the player and the extended copy inserts them, but the standard/pause-fitted MP4 does not narrate them. Do not claim this branch solves standard-mix coverage or generalized speech recovery.
2. **PR #13 remains unverified until CI and the original-host rerun pass.** Its change is test-environment isolation only; it does not change launcher runtime code.
3. **Native Windows full encoding remains untested.** The real-player lock and Docker bind-mount repair passed, but the host's native encoder dependency set was incomplete.
4. **Generation cleanup needs a policy.** Repeated locked repair can leave old unreferenced `.extended-copy-*` generations. Verify when/how safe pruning should occur without deleting a directory that a player still has open.
5. Manual NVDA/Narrator review and full host reboot/persistence were not reported complete. Azure live-provider behavior remains untested and requires explicit consent plus existing approved resources.

## Remote repository and branch state

- Remote `main` is still `d5a174d8f4fd2ada256efe2c82574d087e7aa906` at this check. The owner separately reports the local `C:\\Users\\HP\\Desktop\\CODE\\LabCue` checkout was left untouched at local commit `b5016b3`; that local state is not the remote branch head.
- PR #11 remains open at `8e2858c`; PR #12 remains open at `a6e8548`. The new launcher test follow-up [PR #13](https://github.com/HuMaN-OG/LabCue/pull/13) is based on #10 at `c3c8193`, with head `a892ce14bb9866c0abb9c84610e7b866ff43bcb7`.
- This handoff update is on a separate documentation branch based on #12's exact head. It does not alter any existing review head.
- The owner reports that QA used isolated detached worktrees and disposable containers/volumes/scratch folders; private media and slices were deleted immediately after verification. This is reported local cleanup, not something verified through the remote GitHub API.
- The repository default branch and admin-only protection limitation remain as recorded below; no branch settings were changed.

No PR was merged, no review head was force-pushed or rewritten, no paid resource or live Azure endpoint was used, and no public deployment was performed.

---

## Handoff snapshot · 23 December 2026 (superseded by the 26 December update)

This dated snapshot is the current repository status. The 17 December record below is retained as historical context; references to “current”, “next” and pending work in that older section describe the state at that time, not today. This update changes documentation only. It does not modify any reviewed PR head.

## Current repository and review graph

- Repository: [HuMaN-OG/LabCue](https://github.com/HuMaN-OG/LabCue). Default branch `main` remains at `d5a174d8f4fd2ada256efe2c82574d087e7aa906`.
- All seven open PRs are unmerged and mergeable. No formal PR review submissions or inline review threads were present when checked.
- The original Antigravity Windows commit `e1fd1e303d27ca0e159f400cd1104537e8a701c9` remains an ancestor of PR #4 at `9835cd85b024263bef7482209b2d62bd226f31ff`. The existing PR heads were not changed.
- The dependency chain is verified using GitHub compare: #6 → #5 → `main`; #8 → #6; #11 → #8; #9 → #4; #10 → #9. #4 is the exception: its head contains the preserved Windows commit and compares against current main as two commits ahead / six behind, with merge base `b5016b39934512b7a4e7e74ac604f486ad3b3005`. Do not retarget or merge it automatically.

| PR | Base branch @ exact SHA | Head branch @ exact SHA | Compare result | Latest Actions |
| --- | --- | --- | --- | --- |
| [#4 · Windows launcher readiness](https://github.com/HuMaN-OG/LabCue/pull/4) | `main` @ `d5a174d8f4fd2ada256efe2c82574d087e7aa906` | `codex/labcue-launcher-readiness` @ `9835cd85b024263bef7482209b2d62bd226f31ff` | Diverged; ahead 2 / behind 6; merge base `b5016b39934512b7a4e7e74ac604f486ad3b3005` | [49515126265](https://github.com/HuMaN-OG/LabCue/actions/runs/49515126265) · 2 jobs passed |
| [#5 · Localized review](https://github.com/HuMaN-OG/LabCue/pull/5) | `main` @ `d5a174d8f4fd2ada256efe2c82574d087e7aa906` | `codex/labcue-localized-review` @ `64360a40f90235f35bdd808bdcdfc149e8c2156f` | Ahead 7 / behind 0 | [49518478995](https://github.com/HuMaN-OG/LabCue/actions/runs/49518478995) · 2 jobs passed |
| [#6 · Extended export](https://github.com/HuMaN-OG/LabCue/pull/6) | `codex/labcue-localized-review` @ `64360a40f90235f35bdd808bdcdfc149e8c2156f` | `codex/labcue-extended-export` @ `e25460fb2389a6a71133d5dc6c3afda67a2d0cb8` | Ahead 4 / behind 0 | [49567633715](https://github.com/HuMaN-OG/LabCue/actions/runs/49567633715) · 2 jobs passed |
| [#8 · Export recovery](https://github.com/HuMaN-OG/LabCue/pull/8) | `codex/labcue-extended-export` @ `e25460fb2389a6a71133d5dc6c3afda67a2d0cb8` | `codex/labcue-export-recovery` @ `8153d22ad587692cc53325872b435ddf7a1222d7` | Ahead 4 / behind 0 | [50044930151](https://github.com/HuMaN-OG/LabCue/actions/runs/50044930151) · 2 jobs passed |
| [#9 · Docker stopped probe fix](https://github.com/HuMaN-OG/LabCue/pull/9) | `codex/labcue-launcher-readiness` @ `9835cd85b024263bef7482209b2d62bd226f31ff` | `codex/labcue-docker-probe` @ `8d2846aa95f008f836c22848775974400e0e2012` | Ahead 1 / behind 0 | [51063502270](https://github.com/HuMaN-OG/LabCue/actions/runs/51063502270) · 3 jobs passed |
| [#10 · Windows launcher regression](https://github.com/HuMaN-OG/LabCue/pull/10) | `codex/labcue-docker-probe` @ `8d2846aa95f008f836c22848775974400e0e2012` | `codex/labcue-docker-preflight` @ `c3c8193c734ccc60b59e1910f53d043b3c1df84a` | Ahead 2 / behind 0; additional diff is the launcher regression test | [51063972293](https://github.com/HuMaN-OG/LabCue/actions/runs/51063972293) · 3 jobs passed |
| [#11 · Verifier and locked-file repair](https://github.com/HuMaN-OG/LabCue/pull/11) | `codex/labcue-export-recovery` @ `8153d22ad587692cc53325872b435ddf7a1222d7` | `codex/labcue-verify-and-repair` @ `8e2858c43eecb93bb2b264317e0bf546e159ccc3` | Ahead 4 / behind 0 | [51065725557](https://github.com/HuMaN-OG/LabCue/actions/runs/51065725557) · 3 jobs passed |

### CI verification on the current PR heads

GitHub Actions reports completed-success runs on all seven exact heads above. Job names and logs were inspected, not just the aggregate PR state.

- #4, #5, #6 and #8 each passed the backend/frontend and Docker-build jobs on their recorded heads.
- #9 passed backend/frontend, Docker build and the Windows launcher job. The Windows test runs PowerShell 5.1 with a native subprocess stub; it does not launch a live Docker Desktop daemon.
- #10's latest full run passed backend/frontend, Docker build and Windows launcher jobs. The Windows regression test executes both actual `.cmd` and `.ps1` entry points against an isolated temporary `docker.exe` stub. The job log records **5 passed in 4.31 s**. Earlier run [51063971467](https://github.com/HuMaN-OG/LabCue/actions/runs/51063971467) also passed.
- #11's backend/frontend job ran `python -m pytest -q`: **108 passed, 1 skipped, 1 Starlette deprecation warning in 45.31 s**; the frontend build/typecheck and Playwright browser smoke steps passed. Its Docker job ran `tools/check_offline_export.py` with networking disabled: 3 phrases recognized, repair passed, one inserted caption matched, retained audio similarity 0.999672 and inserted similarity 0.999927. Its Windows publication job ran `tests/test_publication.py` on a Windows runner: **10 passed in 0.16 s**. That open-handle fixture uses synthetic file bytes, not the private recording or a real MP4 playback session.
- These are GitHub Actions results associated with the exact remote heads. They are not a new local checkout/test run by this handoff session. The combined-status API returned no legacy commit statuses; the workflow-run records above are the CI evidence.

### Branch rules and admin-only metadata

The branch-list response for `main` reported `protected: false`; its branch-protection object reported `enabled: false` and no required status checks. The repository rulesets endpoint returned an empty list. The dedicated `GET /branches/main/protection` endpoint returned **403 Resource not accessible by integration**. Accordingly, the accessible GitHub metadata shows no protection/rulesets, but admin-only protection details remain **pending**; no settings were changed. All current branch-list entries were reported unprotected.

## Independent evidence: private recording (Antigravity)

The owner's Antigravity report dated 22 December is separate from CI and synthetic fixtures. It tested the same private 163.37 s, 1080p recording and the same six previously approved selections on #6 `e25460f` and #8 `8153d22`. No private transcript, media, project identifier, precise timestamps or frames are reproduced here.

- On both heads, 12 native detections matched the six baseline selections (6/6); OCR produced 12/12 non-empty outputs, ASR found 23 phrases and the audio analysis reported 53 audible spans.
- Both the standard mix and the optional pause-fitted mix contained **0/6** of the approved missed lines; all six remained player-only. No detected overlap was reported for those mixes.
- The longer export contained all six inserted descriptions, six holds, 29 WebVTT cues and a duration of 195.542 s. The automated boundary check found 0/6 cuts inside an ASR phrase, but 1/6 inside an audible span. The reported pre-cut 50 ms RMS values were 0.0000–0.0002.
- Antigravity did **not** perform human listening of those six transitions. These measurements do not establish that words were not clipped, duplicated, masked or unintelligible. The report explicitly leaves listener verification open.
- The offline verifier failed on #6 and #8 because AAC decoding returned 4,692,992 samples against 4,693,000 expected (−8 samples, 0.33 ms at 24 kHz). A separately padded diagnostic produced similarity values but was not a successful verifier run. On #8, damaged-caption recovery rebuilt the extended copy while all eight original standard-file SHA-256 digests stayed unchanged; Docker restart persistence also passed.
- **No private-recording repeat is reported on #11 at `8e2858c`.** The private 0/6 standard-mix result and six-line extended result must not be attributed to #11 or represented as proof that #11 fixes intelligibility.

## Synthetic, disposable and CI evidence

Keep the following separate from the private recording results.

- #5's synthetic detector benchmark reported 26/0/0 and 9/0/0 TP/FP/FN on the original and additional clip sets (F1 1.000); OCR reproduced 7/9 full-line results. Its stale-tab reanalysis, cancellation and restart checks passed in the independent report.
- #6/#8's synthetic dense-export runs inserted and captioned 6/6 and 60/60 lines in longer MP4s (40.542 s and 465.417 s); the standard mixes remained 0/6 and 0/60. #8's browser/recovery checks covered all 11 downloads, caption damage/rebuild, cue seek and restart. The network-disabled container check is a separate runtime check using the shipped image.
- #9/#10 test the stopped-Docker path with isolated native process / `docker.exe` stubs on GitHub Windows runners. They establish deterministic launcher handling under those stubs, not a live Docker Desktop stop/start or actual volume-preservation test on the owner's machine.
- #11 addresses the verifier's bounded AAC tail discrepancy by normalizing only the comparison tail within the existing one-frame tolerance, reporting the signed `output_sample_delta`, and checking inserted audio and the full caption timeline. Its synthetic verifier tests cover deltas from −1001 to +1001 samples, including −8, reject a truncated voice line and reject silent inserted narration.
- #11 adds a generation selector in `bundles.py` so a complete new directory can be selected atomically when Windows refuses to rename a directory held open by playback. Its publication tests cover an open file handle, a denied rename, interrupted selector replacement, invalid selectors, process exit around the commit point and retry.
- #11 also protects newly rendered pause WAVs with `pause_sha256`. A disposable API test swaps two equal-length narration files and expects the altered file to return 404 rather than serve audio under the wrong caption. Legacy exports without a digest remain supported for compatibility; those older files cannot receive the same content-identity guarantee.

## Reproducible defect status and next checks

| Area | Current status | Required follow-up |
| --- | --- | --- |
| Lost/missed speech in the standard mix | Private trial on #6/#8 still measured 0/6 in standard and fitted mix. #11 does not change that scheduler result. | Do not claim standard-mix speech recovery. Compare by listening and reviewed annotations. |
| AAC tail / verifier mismatch | Reproduced on #6/#8; #11 contains a bounded comparison fix and synthetic regression tests. | Repeat the exact private verifier check on #11 using the same approved recording privately; report only aggregate output and exact SHA. |
| Open-file repair on Windows | Reproduced on #8; #11 changes publication to use a selector when directory rename is blocked. Synthetic real-handle Windows CI passed. | Retest repair while an actual MP4 is open in a Windows player and confirm the old file remains playable plus the new bundle resolves after restart. |
| Stale narration file | Equal-length swapped WAV reproduced on disposable data; #11 adds digest validation and a regression test. | Keep digest-less legacy compatibility explicit; test newly generated exports and post-restart access on a disposable project. |
| Stopped Docker Desktop | #4 failure reproduced; #9 handles native stderr/exit status, #10 covers both launcher entry points with a Windows stub. | Antigravity to test both entry points with Docker Desktop actually stopped and started, without risking the existing container or `labcue-data` volume. |

Remaining independent checks: listen to all six private extended transitions on #11; native Windows Docker Desktop stop/start and actual playback-file lock; manual NVDA/Narrator traversal; full host reboot/persistence if still needed. Use disposable synthetic data for repair/restart and do not upload or publish private trial material.

## Cloud, deployment and preservation boundaries

The latest supplied Antigravity preflight reported Speech missing `AZURE_SPEECH_REGION` and `AZURE_SPEECH_KEY`, Vision unavailable/disabled without an approved key, and Foundry missing endpoint, deployment and API key. No live Azure request, resource provisioning, paid service, or public deployment was verified or authorized in this review. Preserve the local-first/offline path and server-side credentials. Any live provider test requires explicit owner consent and existing approved resources.

No follow-up PR was merged, no branch was retargeted, and no reviewed head was force-pushed or rewritten during this update. The docs refresh is on a separate branch based on #11. Local workstation worktree state cannot be inspected through the connected GitHub API; the earlier Antigravity note about its local checkout is not treated as a current remote-state assertion.

## Current coordination

- [Issue #3](https://github.com/HuMaN-OG/LabCue/issues/3) remains the LC-02 task thread. The 23 December handoff-refresh claim and this documentation-only update are recorded there.
- [Issue #7](https://github.com/HuMaN-OG/LabCue/issues/7) remains the extended-export / repair follow-up thread. Keep per-SHA evidence and private-trial aggregates there.
- Antigravity owns independent private listening and native Windows/Docker Desktop validation. Codex documentation work is limited to this separate handoff branch.
- Keep every follow-up open for independent review. No merge, paid resource, live cloud call or public deployment without explicit authorization.

---

## Historical handoff · 17 December 2026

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

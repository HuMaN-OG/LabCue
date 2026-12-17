# Local API

Launch LabCue on [127.0.0.1:8000](http://127.0.0.1:8000). [Interactive OpenAPI](http://127.0.0.1:8000/docs) and [the schema](http://127.0.0.1:8000/openapi.json) describe the JSON models. Uploads use raw video bytes. Send requests from the local origin. Keep project and job identifiers separate.

## One offline round trip

This Python example uses a disposable local sample project. It reads the assigned revision, saves one decision and verifies the measured export schedule. It does not call Azure.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120, trust_env=False) as client:
    sample = client.post("/api/sample").raise_for_status().json()
    job = sample["job"]
    row = {"id": 1, "text": "Two stations remain.", "review_status": "approved"}
    saved = client.put(f"/api/projects/{job}/review", json={
        "revision": sample["revision"], "cues": [row]
    }).raise_for_status().json()
    approved = [{"id": c["id"], "text": c["text"]} for c in saved["cues"]
                if c.get("review_status") == "approved"]
    result = client.post(f"/api/{job}/render", json={
        "revision": saved["revision"], "cues": approved, "fit_pauses": True
    }).raise_for_status().json()
    url = f"/api/{job}/exports/{result['version']}/review.json"
    report = client.get(url).raise_for_status().json()
    print(report["scheduler"])
```

## Import and monitor

| Method and path | Contract |
| --- | --- |
| `GET /api/health` | Returns runtime capabilities. HTTP 503 indicates missing FFmpeg, missing FFprobe or a failed temporary write. Optional tools have separate flags. |
| `POST /api/jobs/analyze?mode=offline` | Send the video as the body with `Content-Type: video/mp4` or `video/quicktime`. Optional query parameters include `title` and, for hybrid use, `stt`, `tts` and `ocr` set to `local` or `azure`. Defaults are local. Modes are `offline`, `manual`, `hybrid` and `azure`. |
| `GET /api/jobs/{job_id}` | Inspect `status`, `step`, `stage`, `message` and `result`. Terminal states are `completed`, `cancelled` and `failed`. An analysis result is a project. A render result contains the export version, placements and revision. |
| `POST /api/jobs/{job_id}/cancel` | Requests cooperative cancellation. A running media tool can finish its current operation. Finished jobs retain their results. A disk-only running job after restart becomes failed on the next poll. Check saved projects before retrying. |
| `POST /api/offline` | Synchronous offline upload. The corresponding manual, hybrid and full Azure paths are `/api/review`, `/api/hybrid` and `/api/analyze`. |

The returned `project_id` identifies the media workspace. The returned `job_id` identifies a single task. For example, a later render returns a different task ID for the same project. Avoid retrying an upload when only a status request has failed.

## Review and export

| Method and path | Contract |
| --- | --- |
| `GET /api/projects` and `GET /api/projects/{job}` | List catalog summaries or fetch the editable record. Keep the latest `revision`. |
| `PUT /api/projects/{job}/review` | Send `revision` and up to 60 cue edits, each with `id`, `text` (≤240 characters), `review_status` (pending, approved or rejected) and optional `at` in seconds. Optional `transcript` contains one nonblank string per existing segment, in order. Time boundaries stay fixed. |
| `POST /api/projects/{job}/reanalyze` | Supply `revision`, `mode` (offline or hybrid) and provider choices. Preserves reviewed work and checks for a stale revision before analysis. |
| `POST /api/projects/{job}/cues` | Supply `at` and optional text. Append `?revision=N` for this and the next two operations. |
| `DELETE /api/projects/{job}/cues/{cue_id}` | Removes one cue. |
| `POST /api/projects/{job}/cues/{cue_id}/regenerate` | Choose `provider` as `local` or `foundry`. Protected edits return a proposal. Review the proposal before explicitly applying it. |
| `POST /api/{job}/cues/{cue_id}/preview` | Send `text` and optional `tts`, `rate`, `voice`. Returns the audio URL, duration and provider. |
| `GET /api/projects/{job}/waveform` | Returns waveform data. Retrieve evidence from `/api/{job}/media/{name}` using the filenames in the project. |
| `POST /api/{job}/render-async` | Send the complete approved selection with its revision. Optional `rate` ranges from 0.75 to 1.5. `fit_pauses` defaults to false. Synchronous `/render` takes the same body. |
| `GET /api/{job}/exports/{version}/{name}` | Fetch an allowed artifact. `review.json` distinguishes approved events, actual MP4 placements, eligible `pause_audio` and the scheduler counts. Additional audio does not count towards the standard mix. |
| `POST /api/{job}/exports/{version}/extend?revision=N` | Queue an optional local copy of the latest export. Requires a matching revision and saved audio for each missed line. No request body or new synthesis. Poll the returned `job_id`. On success `result` contains `version` and `cached`. |
| `GET /api/{job}/exports/{version}/extended/{name}` | Retrieve `extended.mp4`, `extended.vtt` or `timing.json` after publication. Partial work stays private. |
| `PATCH /api/projects/{job}`, `POST /api/projects/{job}/duplicate` and `DELETE /api/projects/{job}` | Rename using a JSON title, copy a project or remove its local data. Deletion clears the shared response cache. |
| `GET /api/status`, `GET /api/azure/overview` and `POST /api/azure/test` | Inspect configuration, quota and probe status. The final route may make a live request with a service value of `speech`, `vision` or `foundry`. Read [the consent guide](AZURE.md) first. |

Older clients may omit a revision and lose optimistic concurrency checks. On 409 preserve the open draft, reload the latest project in a separate view and reconcile edits. A 429 signals a busy media slot. A 413 indicates a byte limit. A 422 indicates invalid content or a failed media operation. A provider failure can return 503. The service permits a single worker only.


## Extended video contract

Refresh `GET /api/projects/{job}` after completion. The server derives `latest_export.extended_ready` from the complete bundle on disk. No review revision or standard file changes. Repeating the same request reuses a completed copy. An older project missing the saved WAVs needs a fresh standard render. Check the chosen speech provider and consent before regenerating.

The extended MP4 runs at 24 frames per second. In `timing.json` each hold records the cue ID, `source_frame` (number of source frames consumed), `added_frames` and the voice interval `start` to `end` on the **extended** clock, in seconds. A hold begins after the consumed frames and all earlier insertions. Source playback resumes at that same cut. Pair this video with `extended.vtt`. The standard SRT, VTT, WAV, review JSON, events and overlap measurement still use the original clock.

### Checking and repairing a copy

Read the optional fields under `latest_export` on the project response. Older clients can continue using `extended_ready`. These fields are derived on read and leave the saved review and its revision unchanged.

| Response | Meaning and action |
| --- | --- |
| `extended_ready: true` | `extended_timing.duration` is the total length in seconds. Each item in `extended_timing.lines` has `id`, `start` and `end` on the longer clock, ordered by playback. Match by cue ID. |
| `extended_ready: false`, no issue | No checked copy exists yet. Create one if the standard mix missed a line and the saved voice is available. |
| `extended_issue: "incomplete"` | All three extended URLs return 404. Wait for any active job to finish. Use the same revision-checked `POST …/extend` to rebuild from the saved local audio. |
| `extended_issue: "missing_source"` | The standard files or saved narration failed a prerequisite check. Check settings and consent before requesting another standard render. |

LabCue compares the WebVTT text and times with the saved review, checks hold order and duration, and probes the video and audio streams. New timing files include `video_sha256`. Older copies still receive the timeline, caption and stream checks. The server reuses successful checks while file identities, sizes and timestamps stay unchanged. A checksum detects accidental changes. It cannot authenticate a bundle supplied by someone else.

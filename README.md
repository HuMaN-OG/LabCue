# LabCue

[![LabCue CI on main](https://github.com/HuMaN-OG/LabCue/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HuMaN-OG/LabCue/actions/workflows/ci.yml)

**Find the part of a tutorial that the instructor showed without saying it.** LabCue compares screen changes with nearby speech. A reviewer can inspect the exact frames, correct the transcript, approve descriptions and hear where those descriptions fit.

The default workflow runs on one local computer. No Azure account is needed for the demo. The [AI-901 mapping](AI901_MAPPING.md) separates local algorithms, tested HTTP contracts and pending live checks.

![LabCue showing a less-than symbol changing to greater-than, with aligned before and after crops](docs/screenshots/14-local-edit.png)

## Try a review

1. Start the app using the [local setup](#local-setup) and choose **Try Worked Example**. This opens a prepared 24-second project. To run fresh analysis, import [demo/source.mp4](demo/source.mp4) using **Local Offline**.
2. Select the cue at 00:04. Check the filter change against the instructor’s words. Search for “attention” to locate the nearby speech. Edit text under **Instructor Transcript** without changing the time boundaries.
3. Preview a short line such as “Only the two stations needing review remain.” Approve it and choose **Generate Video**. Use **Add Cue** for a missed event.
4. In **Exports**, compare **Original** and **Described**. Check the number narrated in the MP4 alongside detected speech overlap. With dense speech, the player can pause to read remaining lines. The standard MP4 and its captions stay on the original clock.
5. When a line misses the mix, choose **Create extended copy**. Play **Extended** and download **Extended MP4** with **Extended VTT**. The picture and instructor pause for the extra words. This longer version reuses saved speech locally. For a quick example, add a description at 00:23 in the worked example and approve “A download confirmation appears.” before generating the standard export.
6. Select a time beside a cue to play from one second before it. **Original** uses the visual change, **Described** uses the standard narration and **Extended** includes the time added by earlier pauses. Listen for an interrupted word at each pause and check the caption against the audio.

If the longer download fails its checks, reopen the project and choose **Rebuild extended copy**. LabCue reuses the saved voice locally and keeps the prior files in the project folder. If the source files are missing, check the selected speech provider before generating a new standard export.

[Transcript editor](docs/screenshots/11-review-transcript.png) · [Phone layout](docs/screenshots/12-studio-mobile.png) · [Paused playback](docs/screenshots/13-paused-description.png) · [Review extended narration](docs/screenshots/16-narration-review.png) · [Repair a copy](docs/screenshots/17-repair-export.png) · [Evaluation](docs/screenshots/08-evaluation.png)

## Local setup

### Docker Compose

Use a current Compose installation with support for optional `env_file` entries.

```sh
git clone https://github.com/HuMaN-OG/LabCue.git
cd LabCue
docker compose up --build
```

Open [LabCue](http://127.0.0.1:8000) or the [interactive API](http://127.0.0.1:8000/docs). Projects and exports are stored in the `labcue-data` volume. Stop with `docker compose down`. Keep the volume to retain projects and quota records.

### Native development

Use Python 3.12 and Node 22 or newer. This example uses Debian or Ubuntu and Bash.

```sh
sudo apt-get install ffmpeg tesseract-ocr tesseract-ocr-eng pocketsphinx-en-us espeak-ng fonts-dejavu-core
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
(cd frontend && npm ci && npm run build)
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

On Windows, Compose works with Docker Desktop. For a native setup with these media tools on PATH, use `.\Start-LabCue.ps1 -Native` from PowerShell. The Windows startup updates are tracked in [PR #4](https://github.com/HuMaN-OG/LabCue/pull/4).

FFmpeg needs the `asr` filter and English PocketSphinx model data for the built-in speech recognizer. Set `LABCUE_POCKETSPHINX_MODEL` to the directory containing the dictionary, language model and acoustic model if discovery fails. An optional local faster-whisper model is supported. When recognition is unavailable, LabCue still protects detected audio and marks uncertain evidence.

## How it works

```mermaid
flowchart TD
  A["Import MP4 or MOV"] --> B["Validate and normalize with FFmpeg"]
  B --> C["Measure audible spans and transcribe"]
  B --> D["Detect persistent changes and read text"]
  C --> E["Compare words, numbers and operators"]
  D --> E
  E --> F["Review cues and transcript"]
  F --> G["Synthesize and measure approved lines"]
  G --> H["Schedule inside protected gaps"]
  C --> H
  H --> I["Check overlap and mix audio"]
  H --> J["Keep remaining lines for paused playback"]
  I --> K["Write eight export files"]
  F --> L["Project JSON and SQLite catalog"]
  K --> L
  K --> M["Optional extended MP4 and captions"]
  J --> M
```

The diagram shows the offline and hybrid workflows. FastAPI serves the React and TypeScript workspace. A single process coordinates media jobs, FFmpeg, OpenCV and Tesseract. Only configured, explicitly enabled cloud providers can receive data.

| Mode | Frame analysis | Speech and synthesis | Scheduling |
| --- | --- | --- | --- |
| Local Offline | 4 Hz structural comparison, local stroke groups and Tesseract | Local ASR, Flite or eSpeak NG | Weighted ordered placement |
| Hybrid | Same detector with local or optional Azure Vision Read | Select local or Azure Speech per operation | Weighted ordered placement |
| Azure-assisted | 1 Hz candidate frames with a vision-capable Foundry deployment | Azure Speech | Strict placement before the next cue |
| Manual API and prepared example | Reviewer text or pre-authored events | Local voice | Strict placement before the next cue |

**Review controls** include waveform navigation, cue capture, editable speech segments, undo and redo for cue edits, voice preview, evidence zoom and conflict filters. The [keyboard guide](docs/INTERVIEW.md) covers the main shortcuts. [Azure setup](docs/AZURE.md) explains consent and what each probe actually checks.

**Exports** include a described MP4, isolated description WAV, SRT, WebVTT, text transcript, events CSV, review JSON and HTML report. The player can reuse audio for approved lines that missed the mix. The optional longer MP4, its WebVTT captions and `timing.json` form a separate set. Listen to the actual output before sharing it.

## What the tests show

The [recorded comparison](benchmark/results.json) uses one-to-one matching within ±0.5 seconds. The original 14 clips contain 26 reference events. The separate 15 clips include nine edits and six motion or noise controls. The run used 40.76 seconds including generation and OCR, with zero Azure requests.

| Synthetic set | Detector | Hits | False alarms | Misses | F1 |
| --- | --- | ---: | ---: | ---: | ---: |
| Original 14 | 1 Hz thumbnails | 17 | 1 | 9 | 0.773 |
| Original 14 | Previous 4 Hz | 24 | 0 | 2 | 0.960 |
| Original 14 | 4 Hz with local evidence | 26 | 0 | 0 | 1.000 |
| Separate 15 | Previous 4 Hz | 0 | 0 | 9 | Undefined |
| Separate 15 | 4 Hz with local evidence | 9 | 0 | 0 | 1.000 |

**OCR recovered 7 of 9 complete changed lines** after whitespace normalization. A superscript and a footer were incomplete or wrong. A [hash experiment](benchmark/hash_probe.json) missed eight edits when comparing hash equality alone. The [pause experiment](benchmark/pause_fit.json) placed one recorded sentence in 5 of 9 windows with fitting enabled, up from 3 of 9. Detected overlap stayed at zero.

The timestamps come from synthetic construction. These scores do not measure accuracy on lectures, transcription quality or accessibility for viewers. The previous build placed **0 of 6** selected lines in an independent real-recording trial. Repeating that trial with the new player, scheduler and extended copy is a priority.

In a [separate synthetic speech test](docs/EVALUATION.md#extended-video), the standard export fit 0 of 6 lines in 24 seconds. The longer version contained all six and ran 40.542 seconds. A 300-second stress case added 60 lines and ran 465.417 seconds. Both comparisons keep the standard coverage score unchanged.

## Verification and project guides

```sh
LABCUE_REQUIRE_ASR=yes python -m pytest -q
python benchmark/run.py
python benchmark/pause_fit.py
python benchmark/hash_probe.py
python benchmark/dense_export.py
python tools/long_smoke.py
```

- [Latest handoff, platform checks and remaining work](docs/HANDOFF.md)
- [API contracts and revision handling](docs/API.md)
- [Evaluation protocol, design references and limitations](docs/EVALUATION.md)
- [AI-901 study objectives](AI901_MAPPING.md) and [interview walkthrough](docs/INTERVIEW.md)
- [Responsible AI](docs/RESPONSIBLE_AI.md), [security and retention](SECURITY.md), [private deployment options](docs/DEPLOYMENT.md)
- [Contributing and browser tests](CONTRIBUTING.md), [changelog](CHANGELOG.md), [MIT license](LICENSE)

LabCue has no application login or tenant isolation. Keep the service bound to loopback. [Deployment guidance](docs/DEPLOYMENT.md) explains the changes needed for shared access.

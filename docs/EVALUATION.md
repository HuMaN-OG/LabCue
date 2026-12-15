# Evaluation protocol

## What is measured

[The original suite](../benchmark/run.py) constructs 14 screen recordings and 26 timestamps. [A separate generator](../benchmark/controls.py) constructs 15 notebook recordings with different layout, resolution and text. These are developer-authored cases. Independent human ground truth is pending.

The same normalized clip is given to the 1 Hz sampler, the preceding 4 Hz detector and the new detector. Each detection consumes at most one remaining reference within ±0.5 seconds. All three use the existing matching and aggregation functions. F1 is undefined when precision is undefined. The negative controls include a caret, moving and parked pointers, a toast, mild noise and a static screen.

| Population and method | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original · thumbnails | 17 | 1 | 9 | 0.944 | 0.654 | 0.773 |
| Original · previous 4 Hz | 24 | 0 | 2 | 1.000 | 0.923 | 0.960 |
| Original · current 4 Hz | 26 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| Additional · thumbnails | 0 | 0 | 9 | Undefined | 0.000 | Undefined |
| Additional · previous 4 Hz | 0 | 0 | 9 | Undefined | 0.000 | Undefined |
| Additional · current 4 Hz | 9 | 0 | 0 | 1.000 | 1.000 | 1.000 |

The original 4 Hz path still compares 320×180 luminance, structural similarity and a changed-pixel mask with the original global cutoffs. If that path is quiet but some thumbnail pixels differ, an additional test compares the original-resolution strokes in three frames. It checks stability after 250 ms, groups nearby strokes, ignores solid carets and looks for horizontal text context. This recovered a code comment and a slide number. A pointer placed directly against text or a slow scrolling page remains a risk. Events can still be missed between samples, at the end of a clip and after the analysis event limit.

The old and new 4 Hz calls took 1.193 and 1.237 seconds in aggregate on the 14 clips, and 1.099 and 1.174 seconds on the extra 15. These single ordered runs include evidence writing and exclude generation and OCR. Filesystem caching and fonts can affect the comparison. [Full results](../benchmark/results.json) include per-case times.

## What the text says

The OCR check requires the complete changed line, ignoring whitespace only. It compares each expected line with all newly reported lines for that clip. Tesseract recovered **7/9**. It read `g(x) = 7x³ + 9` as `a(x) = 7x3+9` and returned only `13/40` from the footer. The local scanner can retry an enlarged changed row when the first pass is empty or ends in an incomplete expression. It makes no extra cloud requests.

A [separate hash probe](../benchmark/hash_probe.json) measures Hamming distances across frames sampled at 1 and 3 seconds. Eight of nine changed clips produced identical 63-bit full-frame DCT hashes. Using equality to skip processing would discard those events. Exact SHA-256 image matches are still useful for OCR caching.

Speech comparison uses the best individual phrase intersecting ±4 seconds. It normalizes common spoken numbers, operators and powers and checks the order of numeric, operator and negation tokens. A mismatch prevents an “already explained” label. These rules cannot prove semantic equivalence. The limited and supported grades describe available evidence. They are uncalibrated. Review any line with code, mathematics or poor recognition. A withheld suggestion stays recoverable in the inspector.

## Does the viewer hear it?

The [pause test](../benchmark/pause_fit.json) synthesizes one sentence once (2.86 s here) and tries nine fixed gaps from zero to four seconds. Default placement worked in 3/9. Optional bounded tempo adjustment worked in 5/9 with zero detected overlap. The same sentence is reused, so these are nine windows, not nine independent speech samples. A second measurement of the new WAV is required before mixing. Existing placements and the 250 ms speech margins are retained.

The player can also pause video to read missed lines. They stay out of the standard MP4 narration count. Check the HTML report or `review.json` for the count actually mixed. The importance-weighted coverage estimate also credits cues believed explained, so it answers a different question.

## Extended video

A second MP4 costs the viewer more time. It can carry descriptions that the standard timeline would omit. The [dense speech exercise](../benchmark/dense_export.py) replaces the demo soundtrack with repeated local speech, measures audible spans and supplies six scripted descriptions. The longer case cycles through the same lines ten times to exercise 60 cues. These cases evaluate rendering and synchronization. They do not evaluate event detection, ASR, OCR, naturalness or listener comprehension.

| Local synthetic input | Default mix | With tempo fitting | Inserted lines | Matching inserted captions | Longer MP4 | Additional render time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [24 s](../benchmark/dense_export.json) | 0/6 | 0/6 | 6 | 6/6 | 40.542 s | 3.68 s |
| [300 s](../benchmark/dense_export_long.json) | 0/60 | 0/60 | 60 | 60/60 | 465.417 s | 33.66 s |

The renderer chooses a cut after the changed frame. It looks ahead up to one second, normally stopping at the next event. It avoids splitting existing descriptions, prefers a break between transcript segments and then minimizes local audio energy. It may interrupt a word or delay a hold if another description is still playing. Each saved WAV has at least 125 ms of padding on each side. The source audio stops during the hold. Captions spanning that boundary are split and the same instructor text may appear again when the lesson resumes. This avoids inventing word timestamps.

The [verification tool](../tools/verify_extended.py) decodes both MP4 soundtracks and the saved lines as mono audio at 24 kHz. It compares the samples at their stated times with cosine similarity. In the runs above the lowest inserted waveform similarities were 0.999887 and 0.999876 respectively. After removing the added spans, similarity to the standard track was 0.999694 and 0.999688. A silent comparison yields `null`. A high score cannot prove the text is accurate or the pause is appropriate.

### Check a recording privately

1. Create the standard export, then **Create extended copy**. Find the eight characters beside **Export version**. Keep the original project directory intact.
2. Run the command below in that checkout. Replace `VERSION` with the displayed value. With a custom native data directory, set `LABCUE_DATA_DIR` in your shell or use `--folder` with the complete version directory containing `review.json`.
3. Compare the number inserted and the caption matches, and inspect the waveform similarities. Listen to each cut, including any narration already present. Note interrupted words, a wrong held frame, missing audio, skipped selections, misleading captions and obvious level changes. Keep media, paths, identifiers and transcript text private. Share only reviewed summary numbers and sanitized observations.

```sh
python tools/verify_extended.py --version VERSION
# For the running Compose service
docker compose exec labcue python tools/verify_extended.py --version VERSION
```

## Independent follow-up

On the preceding build `3b08b9b`, Antigravity reported 11 events in a 163.37 s unlabelled software recording, nonempty OCR on all 11, 53 audible spans and **0/6** spoken selections. That run cannot establish precision, recall or OCR correctness. Keep the recording private. Repeat with the same six approved descriptions on this branch, fitting off and on. Report how many lines are audible in the file, player-only count, overlap with reviewed speech, errors, latency and memory.

Before using fresh clips, have an independent reviewer mark meaningful changes, exact text and spoken explanations without looking at predictions. Include negative examples, code, slides, mathematics, scrolling, different fonts and accents. Freeze timestamps before comparing both 4 Hz paths. Record misses, false alarms, incorrect operators, duplicated narration, and listener comprehension. Keep synthetic and human findings separate.

## How to reproduce

Use [the setup](../README.md#local-setup) and the same fonts. The recorded environment used Linux, Python 3.12.16, OpenCV 4.14.0, Pillow 13.0.0, NumPy 2.5.5, FFmpeg 7.1.6, Tesseract 5.5.0 and DejaVu Sans. Different renderers can change results.

```sh
LABCUE_BENCHMARK_OUT=/tmp/labcue-result.json python benchmark/run.py
python benchmark/hash_probe.py
python benchmark/pause_fit.py
python benchmark/dense_export.py
python benchmark/dense_export.py --long
python tools/long_smoke.py
```

## Design references

- [Adobe Premiere transcript editing](https://helpx.adobe.com/in/premiere/desktop/edit-projects/edit-video-using-text-based-editing/edit-transcripts-using-text-based-editing.html) informed the decision to keep transcript corrections beside playback.
- [Azure AI Video Indexer search](https://learn.microsoft.com/en-us/azure/azure-video-indexer/video-indexer-search) informed cue search across visible text and nearby speech. LabCue performs this search locally.
- [W3C guidance on extended audio description](https://www.w3.org/WAI/WCAG22/Understanding/extended-audio-description-prerecorded) informed the optional pause-and-resume player and the separate longer version. Automated checks alone cannot establish accessibility conformance.

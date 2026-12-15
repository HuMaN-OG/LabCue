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

The player can also pause video to read missed lines. They stay out of the MP4 narration count. Check the HTML report or `review.json` for the count actually mixed. The importance-weighted coverage estimate also credits cues believed explained, so it answers a different question.

## Independent follow-up

On the preceding build `3b08b9b`, Antigravity reported 11 events in a 163.37 s unlabelled software recording, nonempty OCR on all 11, 53 audible spans and **0/6** spoken selections. That run cannot establish precision, recall or OCR correctness. Keep the recording private. Repeat with the same six approved descriptions on this branch, fitting off and on. Report how many lines are audible in the file, player-only count, overlap with reviewed speech, errors, latency and memory.

Before using fresh clips, have an independent reviewer mark meaningful changes, exact text and spoken explanations without looking at predictions. Include negative examples, code, slides, mathematics, scrolling, different fonts and accents. Freeze timestamps before comparing both 4 Hz paths. Record misses, false alarms, incorrect operators, duplicated narration, and listener comprehension. Keep synthetic and human findings separate.

## How to reproduce

Use [the setup](../README.md#local-setup) and the same fonts. The recorded environment used Linux, Python 3.12.16, OpenCV 4.14.0, Pillow 13.0.0, NumPy 2.5.5, FFmpeg 7.1.6, Tesseract 5.5.0 and DejaVu Sans. Different renderers can change results.

```sh
LABCUE_BENCHMARK_OUT=/tmp/labcue-result.json python benchmark/run.py
python benchmark/hash_probe.py
python benchmark/pause_fit.py
python tools/long_smoke.py
```

## Design references

- [Adobe Premiere transcript editing](https://helpx.adobe.com/in/premiere/desktop/edit-projects/edit-video-using-text-based-editing/edit-transcripts-using-text-based-editing.html) informed the decision to keep transcript corrections beside playback.
- [Azure AI Video Indexer search](https://learn.microsoft.com/en-us/azure/azure-video-indexer/video-indexer-search) informed cue search across visible text and nearby speech. LabCue performs this search locally.
- [W3C guidance on extended audio description](https://www.w3.org/WAI/WCAG22/Understanding/extended-audio-description-prerecorded) informed the optional pause-and-resume player. Automated checks alone cannot establish accessibility conformance.

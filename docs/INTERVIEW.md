# Portfolio and Interview Notes

**Title:** LabCue — AI-Powered Video Accessibility and Audio Description Studio

## 30-Second Pitch
LabCue helps make educational software tutorials accessible to blind and low-vision learners. Many tutorials show critical UI changes, code edits, or confirmation messages without describing them aloud. LabCue uses OpenCV and OCR to detect persistent visual changes, compares them against nearby speech transcripts, lets a human reviewer approve or refine concise descriptions in a waveform-synchronized studio, measures actual synthesized voice duration, and schedules descriptions into safe pauses without overlapping instructor speech.

## Architecture Summary
1. **Media & Waveform Pipeline (`media.py`)**: FFprobe validates containers/streams/dimensions; FFmpeg normalizes to 720p H.264/AAC, extracts 16 kHz mono PCM, detects audible speech spans (`silencedetect`), computes 480-bin RMS waveform peaks (`waveform.json`), and captures poster/strip thumbnails.
2. **Evidence-Grounded Analysis (`engine.py`)**: Samples at 4 Hz, computes regional pixel-change masks and approximate global SSIM, filters brief flicker via 0.25s persistence checks, extracts OCR lines via Tesseract (or optional Azure Vision), aligns ±4s transcript context lexically, and attaches concrete `evidence_summary` items.
3. **Pareto-Frontier Narration Scheduler (`timeline.py`)**: Synthesizes approved narration first to measure exact WAV duration, then solves ordered weighted scheduling over `(finish_time, importance - delay_penalty)` so high-importance cues fit inside available gaps with verified `0.000s` protected-speech overlap.
4. **Human-in-the-Loop Studio (`frontend/`, `app.py`)**: React + TypeScript studio with synchronized Canvas waveform & thumbnail timeline, cue creation/deletion/dragging, TTS audio preview, undo/redo, human-edit overwrite protection, and 8 downloadable exports.
5. **Opt-In Azure Integration (`azure_services.py`, `vision.py`, `cloud_guard.py`)**: Independent REST adapters for Azure Speech STT/TTS (with SSML `<prosody rate>`), optional Vision Read, and batched Microsoft Foundry GPT-Vision, gated behind explicit consent and durable SQLite monthly quota reservations.

## Viva Q&A
- **Why synthesize audio before scheduling?** Spoken duration varies with text length, voice, and speaking rate; measuring the real WAV length ensures a cue only enters a pause where it actually fits without clipping or overlapping dialogue.
- **How does LabCue prevent AI from overwriting human work?** Manual edits set `human_edited=True`. Calling `/regenerate` returns a proposal with `human_protected=True` instead of silently replacing text unless the reviewer explicitly confirms.
- **Why did the 14-clip benchmark report `F1 0.960` instead of `1.000`?** Two synthetic events (a single-line code comment and a single-digit slide number change) altered fewer than 0.5% of pixels in 320×180 frames, demonstrating an honest trade-off between noise suppression and micro-text sensitivity—and why manual `+ Add Cue` authoring matters.
- **How are prompt injections from on-screen text mitigated?** Untrusted OCR/transcript strings passed to Foundry are wrapped in `<untrusted_transcript>` tags with explicit system-prompt instructions to treat them purely as data, and responses are strictly JSON-schema validated.
- **Why use Docker instead of serverless hosting?** FFmpeg transcoding, OpenCV decoding, Tesseract OCR, and local TTS require stateful local media storage and longer execution budgets than serverless functions allow.

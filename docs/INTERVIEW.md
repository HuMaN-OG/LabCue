# Portfolio and interview notes

**Title:** LabCue — Evidence-Grounded Audio Description for Software Tutorials

Verified resume bullets:
- Built a local-first accessibility workflow with FastAPI, OpenCV, OCR and offline speech recognition, generating timestamped, editable descriptions from visual evidence.
- Implemented measured-duration, importance-weighted narration scheduling and seven export formats; validated a 24-second tutorial with three detected visual events and zero overlap against protected intervals.
- Added independent Azure Speech REST adapters, optional Vision/Foundry integration, explicit consent, persistent request limits and caching; Azure live validation pending. Tested 16 automated cases, including mock cloud failures and actual media export.

30-second introduction: LabCue makes software tutorials more accessible by detecting visual changes that the instructor may not explain, collecting before/after evidence and suggesting concise descriptions. A reviewer approves or edits the cues and the system fits recorded narration into safe pauses without extending the video. It can run offline and integrate Azure Speech when a verified free resource is available.

Technical explanation: FFprobe validates the video, FFmpeg normalizes streams and measures non-silent spans. OpenCV samples persistent regional changes, Tesseract extracts visible text, PocketSphinx generates approximate transcript timing, and lexical similarity flags possible redundancy. The review UI preserves uncertainty. TTS generates actual waveforms; a Pareto-frontier scheduler prioritizes cues without overlapping protected intervals. SQLite catalogs persistent projects and FFmpeg mixes approved narration. Azure Speech STT/TTS REST modules are implemented and mock tested, not live verified.

Viva Q&A:
- Why not ordinary captions? Captions primarily represent audio, while LabCue adds missing visible interface context.
- What is the novelty? Evidence-to-review-to-scheduling pipeline, not a claim of novel research or a generic model wrapper.
- What is OCR? Optical character recognition extracts visible text from frames.
- What does SSIM measure? Structural similarity between images; here global approximation plus regional differences flags persistent changes.
- Why synthesize first? Actual voice duration determines whether a cue can fit in a gap.
- What if no gap exists? Keep the cue in the written transcript rather than covering instructor speech.
- What is Azure Speech? Microsoft's cloud speech recognition and neural speech synthesis service; the project includes gated REST adapters.
- Does the project require paid Azure? No. Offline is default; verified F0 Speech is optional. Foundry inference is not assumed free.
- Is the accessibility score certification? No, it is the weighted proportion of detected events explained or reviewed/narrated.

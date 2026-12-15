# Interview and viva walkthrough

## A 30-second explanation

A tutor can say “change this condition” while switching a less-than sign to a greater-than sign. A listener may miss which condition changed. LabCue detects the visual edit, compares it with the instructor’s speech and shows a reviewer the before and after frames. The reviewer can approve a clearer sentence. LabCue measures the recorded sentence before placing it in a pause. When the lesson is too dense, the player can pause to read it or I can export a longer video with synchronized captions.

## A two-minute demonstration

1. Import `demo/source.mp4` with **Local Offline**. Explain how a prepared example differs from freshly computed output.
2. Select the first cue, compare the evidence, correct a transcript line and preview an approved description. Use **Space** to play, **J/L** to seek and **[ / ]** to move among filtered cues. **A/R** approves or rejects the selected cue.
3. Generate the export. Show the actual number spoken in the MP4 and detected overlap together. Open the separate waveform audio or `review.json` to inspect what was mixed.
4. In **Evaluation**, show a missed OCR symbol even though its event timestamp was correct. In **AI Services**, explain exactly which provider operations have been confirmed.

## Questions to expect

**Why do tiny code edits need a second detector?**

A full-frame average can hide the few pixels of a changed operator. The additional detector checks whether those strokes stay in place on a line of text. In a separate probe, full-frame hash equality would have skipped eight of nine edits.

**What makes the system intelligent?**

OCR and speech recognition translate visual and audio inputs into text. The offline comparison checks shared words, numbers and operators. The scheduler optimizes placement using measured duration. The optional Foundry adapter can propose descriptions from image pairs and speech. No custom training was performed.

**Is an F1 of 1.000 enough?**

It covers timing on controlled clips. On the separate nine text edits, OCR reproduced seven full changed lines. A wrong sign can reverse a program’s meaning, so the reviewer sees the original frames.

**Why synthesize before scheduling?**

Word count cannot predict exact speech duration. The default scheduler measures the actual WAV. Optional pause fitting remeasures a slightly faster copy and keeps the original if the copy cannot fit. Speech and detected audio spans stay protected.

**What can zero overlap hide?**

An older run placed zero out of six approved lines and still reported zero overlap. Check the numerator, denominator and actual audio. If a line is missing, play the extra audio in the comparison player or render the longer copy. The longer video pauses the picture and source audio together. Its extra seconds are the cost of including the missed lines. Show both durations alongside the spoken counts.

**Which Azure services ran?**

The verified run used local processing. Azure Speech, Vision and Foundry adapters have mock-based tests. Real provider inference remains unverified. Only claim the exact operation shown in a sanitized live result.

**Where would you host it?**

For the current demo, one local Docker container with a persistent volume. For shared use, add identity and project authorization, a durable job queue, private media storage and transactional coordination. See the [deployment decision](DEPLOYMENT.md).

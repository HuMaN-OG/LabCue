# AI-901 course mapping

Official Microsoft [study guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/ai-901), updated November 23, 2026, lists identify AI concepts/capabilities (40–45%) and implement AI solutions using Microsoft Foundry (55–60%). LabCue demonstrates a subset, not the entire exam.

| Objective | Implementation | Verification |
|---|---|---|
| AI workloads: speech, vision, information extraction, text analysis | PocketSphinx/faster-whisper option, Tesseract OCR, regional visual detection, lexical matching | PocketSphinx and Tesseract ran on sample; optional Whisper untested |
| Responsible AI | Review required, evidence links, uncertainty, privacy modes, consent | local workflow tested; independent audit pending |
| Azure Speech in Foundry Tools | Independent REST STT and neural TTS | mock tested, live credentials pending |
| Vision capabilities | optional Azure Vision Read, local OCR | adapter implemented; live pending |
| Generative AI prompts / multimodal visual interpretation | optional Foundry vision prompts and validated JSON | legacy mock tested; no real model deployed |
| Model deployment and configuration | documented resource choice and optional deployment config | no resource provisioned |
| Foundry SDK chat/agent, image generation, Azure Content Understanding | not implemented | out of scope |

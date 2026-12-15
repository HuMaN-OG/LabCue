# AI-901 learning objectives in LabCue

The [Microsoft Learn AI-901 study guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/ai-901/) is the reference for this mapping. A local demonstration proves the workflow. Live cloud claims require separate evidence for each operation.

| Objective area | Demonstration in LabCue | Evidence and boundary |
| --- | --- | --- |
| Identify AI workloads | Compare image changes with extracted text, recognition and speech synthesis. | Import the sample in offline mode. Look for distinct detector, OCR, ASR and voice labels. Pixel differences and the scheduler are deterministic algorithms. |
| Choose model capabilities and configuration | A vision-capable model can accept paired images and nearby transcript text. A text-only connection test cannot validate image input. | Inspect `Azure.describe` in [azure_services.py](azure_services.py). Batched inputs and output validation are tested using mock HTTP. |
| Computer vision and image interpretation | Compare 4 Hz structural similarity with a local stroke detector. Inspect the operator highlighted in the evidence panel and the optional Vision Read adapter. | [Detector results](docs/EVALUATION.md) show 26/26 events and 7/9 complete OCR lines on different synthetic sets. Local Tesseract ran. Azure Vision was mocked. |
| Speech capabilities in Foundry Tools | Compare offline transcription and narration with the optional Azure Speech REST adapters. | The real local workflow produced WAV audio. The Speech HTTP contract is tested. The [live verification procedure](docs/AZURE.md) requires authorized resources. |
| Text analysis and information extraction | Compare OCR tokens against individual phrases, including values, operators and negation. | [Alignment tests](tests/test_local_changes.py) cover cases where similar words express a different number or sign. This comparison is lexical. |
| Responsible AI | Review uncertain evidence, retain human edits and inspect the final mix. Explain which material leaves the machine. | [Responsible AI notes](docs/RESPONSIBLE_AI.md) cover reliability, fairness, privacy, inclusiveness, transparency and accountability. Learner evaluation remains open. |
| Governance and cost | Demonstrate explicit opt-in per service, usage reservations before paid operations and cache invalidation after credential rotation. | [Guard](cloud_guard.py) and [tests](tests/test_review_integrity.py) exercise failure and budget paths. A local limit cannot guarantee cloud billing. |

The project does not demonstrate custom training, Foundry Agent Service, generative image creation or Azure Content Understanding. These areas remain outside the demonstrated scope. Use the [viva walkthrough](docs/INTERVIEW.md) to explain that boundary.

# Responsible AI and security

- Inclusiveness: aim to make otherwise silent visual transitions understandable; captions and written transcript are retained, including text-only cues. Application offers keyboard controls and status text, but has not received a WCAG audit or independent evaluation by blind learners.
- Reliability and safety: OCR and ASR can misread text, sample rates can miss brief transitions, and visual changes do not establish user intent. Review before approval. Protected-interval overlap is checked, not guaranteed for all speech; faint audio may be missed by the detector.
- Fairness: current tested speech model is English-only and synthetic sample coverage is narrow; accents, languages, contrast and screen layouts require additional testing.
- Transparency: provider labels distinguish local and cloud paths, and heuristic coverage does not certify accessibility.
- Accountability: human reviewers can edit or reject suggestions. Report defects with a non-sensitive synthetic recording.
- Privacy: local processing by default; cloud services receive only selected material. Never upload sensitive media without consent. Project deletion removes local media and clears local cloud-response cache; provider retention and quota counters are separate.
- Security: localhost binding, trusted Host header, cross-site request rejection, limited media streams and upload size, UUID paths, allowlisted downloads, safe subprocess argument vectors, escaped HTML/CSV and secret-free Git configuration. This is a single-user local app, not an authenticated multi-tenant public service. Do not expose it to the internet.

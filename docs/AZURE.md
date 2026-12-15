# Azure Configuration and Cost Control

Official Microsoft documentation references:
- [Azure AI Speech Overview](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/overview)
- [Text-to-Speech REST & SSML](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-text-to-speech)
- [Speech-to-Text REST](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-speech-to-text)
- [Microsoft Foundry GPT with Vision](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/gpt-with-vision)

## Safety Guardrails (`cloud_guard.py`)

LabCue keeps all cloud calls **off by default**. Before any remote request leaves the backend:
1. `LABCUE_CLOUD_CONSENT=yes` must be set in `.env` or environment variables.
2. Per-provider confirmation (`LABCUE_SPEECH_F0_CONFIRMED=yes`, `LABCUE_VISION_F0_CONFIRMED=yes`, `LABCUE_FOUNDRY_APPROVED=yes`) must be set.
3. `Guard` reserves conservative monthly units in `data/usage.sqlite3` (`stt`: 3,600s, `tts`: 50,000 bytes, `foundry`: 10 calls, `ocr`: 100 calls) and caches identical responses by SHA-256 request fingerprint.

> **Important**: Local quota reservations are client-side guardrails, **not guaranteed Azure billing caps**. Always monitor Azure Cost Management and verify resource SKUs in the Azure Portal.

## Step-by-Step Setup

### 1. Azure Speech (Free F0 Recommended)
1. In the Azure Portal, create or open a **Speech** resource on the **Free F0** pricing tier.
2. Copy `.env.example` to `.env` in the workspace root:
   ```env
   LABCUE_CLOUD_CONSENT=yes
   LABCUE_SPEECH_F0_CONFIRMED=yes
   AZURE_SPEECH_REGION=eastus
   AZURE_SPEECH_KEY=your-speech-key
   ```
3. For a Speech resource that requires a custom subdomain, set `AZURE_SPEECH_STT_ENDPOINT` to its HTTPS resource root such as `https://your-resource.cognitiveservices.azure.com`. Leave it empty to use the regional short-audio endpoint. Synthesis and the voice list use the configured region.
4. Restart LabCue. In **AI Services**, **Check voice list** tests access to the regional voice catalogue. To test actual recognition and synthesis on the bundled synthetic clip, run this command only after approving the resource and its usage.
   ```sh
   python tools/check_azure.py --provider speech --live
   ```
   Supported SSML voices include `en-US-JennyNeural`, `en-US-GuyNeural`, `en-US-AriaNeural`, `en-GB-SoniaNeural`, and `en-IN-NeerjaNeural` with speaking rate control (`0.75x`–`1.50x`).

### 2. Microsoft Foundry Vision (Optional, Metered)
Foundry vision inference is **disabled by default** and is not assumed free. Only if you have approved credits/allowance and an existing vision-capable deployment (e.g., `gpt-4o` or `gpt-4o-mini`):
```env
LABCUE_FOUNDRY_APPROVED=yes
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_DEPLOYMENT=your-vision-deployment
AZURE_OPENAI_API_KEY=your-api-key
```
Both `*.openai.azure.com` and `*.services.ai.azure.com` `/openai/v1/chat/completions` endpoints are supported. Requests are automatically batched into chunks of at most 4 before/after pairs (8 images) to stay within the 10-image-per-request limit.

### 3. Azure Vision 4.0 Read (Legacy Optional)
Azure Vision 4.0 Read (`2024-02-01`) is optional and scheduled for retirement in September 2028; local Tesseract OCR is recommended by default.


## What verification covers

`python tools/check_azure.py --provider speech` checks local settings without a network request. Substitute `vision` or `foundry` to check the other providers. The dashboard and CLI use the same server settings. Keep keys in the server environment and leave consent off for local work.

| Provider | Dashboard request | Explicit CLI check with `--live` |
| --- | --- | --- |
| Speech | Fetches the voice list | Transcribes demo audio and measures a synthesized WAV |
| Vision | Reads a sample frame | Requires OCR lines from the sample frame |
| Foundry | Sends a short text chat | Sends a before/after frame pair and validates the returned cue list |

Live probes bypass cached responses and leave the normal cache intact. Metered requests reserve local units first, including failed requests. A POST is sent once per reservation. A successful probe records its scope and time. Recheck after resource or credential changes. A model can legitimately omit uncertain cues.

The controlled tests in [the handoff](HANDOFF.md) use mock HTTP responses for cloud contracts. No live Azure account was verified during that run.

## Interpreting saved probes

Missing settings show `not_configured`. Credentials without the required consent and approvals show `disabled`. A valid opted-in configuration can be `configured_untested` until a check runs. The dashboard identifies a successful voice-list, sample OCR or text-chat request separately. The speech recognition and synthesis operation checks require the explicit CLI procedure above. A blank sample OCR response is a failed check.

Guard scopes result caches and saved probe identities to the provider configuration. A key, region, resource or deployment change prevents reusing the related result. Rotation leaves existing quota reservations intact. The browser receives the status, timestamp and sanitized details. It never needs a provider key.

The latest handoff includes no live Azure result. For an authorized future run, keep the operation, deployment class, time, commit, number of returned phrases or lines, audio duration and reserved units. Exclude secrets, full endpoints, private transcripts and raw payloads from public evidence.

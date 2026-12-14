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
3. Restart LabCue (e.g. `docker compose up --build`), open **AI Services** in the Studio, and click **Verify Live**—or run:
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

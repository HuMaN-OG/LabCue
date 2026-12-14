# Azure configuration and cost control

Official sources checked December 8, 2026: [Speech pricing](https://azure.microsoft.com/en-us/pricing/details/speech/), [Speech quotas](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-services-quotas-and-limits), [regions](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/regions), [short speech REST](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-speech-to-text-short), [Azure for Students](https://learn.microsoft.com/en-us/azure/education-hub/about-azure-for-students), [Vision migration](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/migration-options).

Azure Speech F0 lists five hours of real-time transcription and 500,000 neural TTS characters monthly. LabCue reserves at most 3,600 estimated STT seconds and 50,000 TTS request bytes per month, plus 100 optional OCR requests and 10 explicitly approved Foundry calls. It charges quota reservations before requests (including failed calls), stores cached responses and does not auto-retry. These are local conservative limits, **not guaranteed billing caps**; other tools can use your Azure quota, costs can change, and the application's confirmation is not a remote SKU verification. Confirm the resource in the Azure portal first. Check Cost Management and never upgrade to pay-as-you-go for this project. Do not assume eligibility or unused credits.

## Speech

1. Sign in at portal.azure.com with a verified student subscription (Azure for Students offers $100 credit without a card to eligible students; availability must be checked).
2. Create or choose a standalone Speech resource only if the pricing tier explicitly reads Free F0. Select a supported region; centralindia supports core speech workloads, but F0 availability is subscription-specific. Stop if F0 is unavailable. Do not create any paid resource.
3. Copy `.env.example` to `.env`. Set `AZURE_SPEECH_REGION` to the resource region and `AZURE_SPEECH_KEY` to a key, `LABCUE_CLOUD_CONSENT=yes`, `LABCUE_SPEECH_F0_CONFIRMED=yes`. These attestations are manual. Keep secrets on the backend.
4. Restart. Select Speech recognition and/or narration independently. Azure receives segmented audio or approved text, depending on selection. For live verification, run `python tools/check_azure.py --provider speech --live` using the same environment as the server; this sends the bundled sample audio and a short text. The short-audio REST recognizer may miss words in dense speech; it is not continuous SDK recognition.

## Optional Vision and Foundry

Azure Vision Image Analysis 4.0 Read API uses `2024-02-01`; it is deprecated with retirement scheduled for September 25, 2028. Use local Tesseract by default. Only for an existing verified F0 resource, set `AZURE_VISION_ENDPOINT`, `AZURE_VISION_KEY`, `LABCUE_VISION_F0_CONFIRMED=yes`, and cloud consent. Test explicitly with `python tools/check_azure.py --provider vision --live`. The provider sends before/after JPEG evidence; no API dependency is required offline. Availability and free-tier allowance for your actual account have not been verified.

Foundry vision-capable deployment is **disabled by default**, not a free service. Only after explicit approval of the metered inference and verification of credits/pricing, set `LABCUE_FOUNDRY_APPROVED=yes`, `AZURE_OPENAI_ENDPOINT` (standard HTTPS `.openai.azure.com` endpoint), `AZURE_OPENAI_DEPLOYMENT`, `AZURE_OPENAI_API_KEY`; set cloud consent and use `python tools/check_azure.py --provider foundry --live`. For advanced UI use Speech F0 too. REST v1 chat completions must accept image inputs for the chosen deployment; no automatic deployment. No remote service was verified in this release. Mock transport success is not a live call.

For the intended zero-personal-expenditure workflow, leave Foundry disabled, use only verified free Speech if available, and keep all other processing local.

# Deployment Readiness & Security Model

LabCue runs stateful, CPU-bound FFmpeg, OpenCV, and OCR subprocesses alongside local SQLite/JSON storage. Do not deploy it to short-timeout serverless functions (such as standard Vercel Serverless or AWS Lambda) or expose the unauthenticated local workspace directly to the public internet.

## Recommended Local Execution

Use `docker-compose.yml` or `Start-LabCue.cmd`:

```sh
docker compose up --build
```

- Binds strictly to `127.0.0.1:8000` (not `0.0.0.0` on the host network).
- Persists SQLite catalog, project JSON, uploaded videos, and exports in the `labcue-data` volume (`/app/data`).
- Runs inside the container as non-root user `labcue` with an active `/api/health` Docker health check.

## Cloud Container Hosting (Azure Container Apps / Azure App Service)

If deploying a shared demonstration instance to **Azure Container Apps** or **Azure App Service for Containers**:

1. **Compute & Timeouts**: Allocate at least 2 vCPU and 4 GiB RAM per replica so 720p H.264 normalization and 4 Hz OpenCV decoding stay responsive; configure ingress timeouts >= 120s (though `/api/jobs/analyze` and `/api/{job}/render-async` already decouple heavy work into background threads).
2. **Persistent Storage**: Mount Azure Files (`/app/data`) if multi-restart persistence is needed; otherwise treat ephemeral container storage as session-scoped and enforce retention cleanup.
3. **Access Control & Abuse Prevention** (required before public exposure):
   - Enable Microsoft Entra ID Easy Auth (App Service / Container Apps built-in authentication) or an authenticating reverse proxy; LabCue itself is single-user by design.
   - Update `TrustedHostMiddleware` allowed hosts in `app.py` via an explicit environment allowlist for the assigned custom/container FQDN.
   - Keep `LABCUE_MAX_BYTES` (default 200 MiB) and `LABCUE_MAX_SECONDS` (default 300s) bounded, and enforce per-IP upload rate limits at Azure Front Door / reverse proxy.
4. **Azure Cost Controls**:
   - Store `AZURE_SPEECH_KEY`, `AZURE_OPENAI_API_KEY`, and `AZURE_VISION_KEY` in Azure Key Vault / Container App Secrets (never in container images or `.env` in Git).
   - Keep `LABCUE_FOUNDRY_APPROVED=no` unless metered vision inference budget is explicitly approved.

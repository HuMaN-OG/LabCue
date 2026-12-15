# Deployment decision

**Use local Docker Compose for the AI-901 demonstration.** LabCue processes untrusted media with native tools, stores project data on disk and coordinates a single worker. No public service has been deployed. The current app has no user authentication.

| Option | Cost drivers | Suitability today |
| --- | --- | --- |
| Existing Windows or Linux computer with Docker | CPU, free disk space and power on existing hardware. No provider calls needed. | Best fit for the portfolio demo. Keep the host binding at `127.0.0.1`. |
| Single private Linux VM with persistent block storage | Runtime, disks, backups, network traffic and optional AI usage. Size from measured CPU and disk usage on representative recordings. | Plausible for one supervised reviewer. Require restricted network access and an authenticated tunnel. Preserve a local filesystem for SQLite and use secure backups. |
| Azure Container Apps with separate durable services | Container execution, ingress requests, media storage, database, queue, logs, egress and AI calls. | Future option for intermittent shared use. Requires durable workers, shared coordination, user isolation and replacing the current storage layer. |

Compare regional rates and the account’s remaining allowance before provisioning. Consumption scaling can reduce idle compute charges. Storage, external services and active processing have their own costs. No spend estimate or availability guarantee is implied.

## Private demo checklist

1. Use a trusted, updated host. Keep the sample offline with `LABCUE_CLOUD_CONSENT=no` and an empty cloud configuration.
2. Run `docker compose up --build`. The image runs as `labcue`. The host exposes only loopback port 8000 by default. Check [runtime health](http://127.0.0.1:8000/api/health). A failing write probe or missing FFmpeg or FFprobe returns HTTP 503. Inspect optional ASR and OCR separately.
3. Import the synthetic demo, review a cue, preview its voice and generate the eight files. Restart the service with the same volume and reopen the project.
4. Keep one instance and one Uvicorn worker. The media slot, running threads and job map are process-local. Interrupted jobs require a deliberate retry.
5. Back up the entire data volume while the app is stopped. Restore to a separate test volume before relying on the backup. Follow the [retention checklist](../SECURITY.md). For rollback keep the previous image and a matching data backup.

## Before hosted access

**Storage**. The catalog and usage database use SQLite WAL. Use a filesystem local to one host. Mounting a network share such as Azure Files for these databases is unsuitable. For distributed instances, move project metadata, revisions and quota reservations into a transactional database. Use private object storage for media and short-lived authorized downloads.

**Access**. Add authenticated identity, project-level authorization on every route, scoped worker credentials, TLS, an explicit trusted host and proxy configuration, request limits, quotas per user and account, and deletion controls. Keep credentials in a secret store. Test two accounts with overlapping activity before admitting users.

**Processing**. Separate request handling from queued media work. Persist job ownership, progress and cancellation with leases. Make retries idempotent, especially for paid calls. Bound runtime, memory, disk and concurrency. Exercise worker restarts, disk exhaustion, failed media probes, provider rejection and restore from backups.

**Evidence**. Validate a fresh deployment with the offline suite and an approved recording. Publish only sanitized counts and synthetic screenshots. Continue to require reviewer inspection for accessibility claims.

[SQLite WAL constraints](https://sqlite.org/wal.html) · [Azure Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing) · [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/)

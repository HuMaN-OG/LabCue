# Security and privacy

LabCue is intended for one trusted reviewer on a local machine. Anyone who can access the service can interact with the workspace. Host and origin checks reduce accidental exposure. They do not establish identity. Keep host ports on loopback, run one worker and avoid public tunnels.

## Data and retention

- Uploads are counted as they arrive. The default limits are 200 MiB and 300 seconds. FFprobe validates the MOV family and video dimensions. Normalized videos are bounded to 1280×720, with local audio extraction.
- The working directory defaults to `data/` or `/app/data` inside Docker. It can contain normalized videos, evidence images, waveform data, transcripts, user text, preview audio, versioned exports, saved narration WAVs, extended video and caption files, job snapshots and provider responses. Protect it as sensitive data.
- Saved projects remain until deleted. New exports can coexist with previous versions. There is no automatic expiry. Monitor free space and remove unused projects from **Projects** after saving any wanted files.
- Deleting a project removes its workspace, catalog entry and matching job records and clears the shared provider cache. Monthly quota usage is preserved. Copies, downloaded files and backups have their own retention. File deletion does not guarantee secure erasure.
- Extended rendering uses local scratch space for decoded audio and a second video. Estimate temporary PCM space as 192 kB multiplied by the sum of both durations in seconds. Allow additional space for individual lines and compressed files. Cancellation takes effect between media steps. The next attempt for the same version removes its abandoned `.extended-work` directory.
- Repair keeps a damaged copy under `.extended-prior-<random ID>` in its export version directory. These files can include manual caption edits and private video. They are unavailable through the download routes and remain on disk until removed or the project is deleted. Allow space for both copies. Before cleanup, stop the service, back up the project and confirm the repaired version plays with the right captions.
- A crash can leave partial folders or media. Stop the service, back up the volume and reconcile records against the project catalog and job states before cleaning abandoned files. Never remove the active SQLite files or reset the quota database to recover space.

## Cloud handling

Keep `.env` outside Git and images. Only upload recordings you have permission to process. Check selected providers and consent before any live probe. Cache entries and verification records are scoped to the provider settings. Rotating credentials prevents reusing old results. Review [cloud guard details](docs/AZURE.md) and use resource-side budgets and alerts.

## Reporting

Use private vulnerability reporting on the repository if enabled. Otherwise contact the maintainer privately. Include the commit, environment, observed behavior and a minimal synthetic example. Exclude secrets, provider payloads, private media, transcripts and account identifiers. Follow [the hosting checklist](docs/DEPLOYMENT.md) before any shared deployment.

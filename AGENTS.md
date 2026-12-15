# Working on LabCue

LabCue is a single-user tutorial review studio. Start with the [workflow and architecture](README.md), the [integration record](docs/HANDOFF.md), and the [open issues](https://github.com/HuMaN-OG/LabCue/issues). The issue thread is the shared task board.

- Fetch the remote and inspect branches, worktrees, outstanding reviews and local changes. Before editing, claim the issue with the owner, branch, files, acceptance checks and blockers. Coordinate overlapping work through the issue. Use a separate branch or worktree.
- Preserve the local offline path. Keep cloud consent explicit, budgets enforced and credentials server-side. Use only synthetic or approved recordings for tests and screenshots.
- Treat transcript timings, approved or rejected decisions, human edits, and frame pairs as reviewer data. A failed write must leave the draft recoverable. Keep single-process media coordination unless replacing it with a tested shared lock.
- Edit React sources under `frontend/src`. Build from `frontend` and include the generated `web` changes. Avoid editing generated bundles directly.
- Use [the contribution checks](CONTRIBUTING.md). Fetch again before committing or merging and preserve concurrent changes. Link the pull request to its issue, include test evidence, and record any remaining limitations.

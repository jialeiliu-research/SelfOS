# Conversation schedule

Open **Settings > Knowledge and life tools > Conversation schedule**. Scheduling is disabled by default. Choose configured conversation sources, an interval (15 minutes, one hour, six hours or daily), and a maximum of 1–12 model requests per run. Save to enable; the first run waits one full interval. Opening or saving these settings does not read conversation bodies or call a model.

SelfOS schedules work only while its server is running. After sleep or restart, missed intervals become one bounded run rather than a burst. Each run processes at most two conversation parts. Local discovery advances through at most 2,000 directory entries per step and reads at most two files, each no larger than 8 MiB. Pure indexing steps continue after one second; model-running admissions retain your chosen interval. After restart, directory iterators replay their saved position in bounded steps, so large sources need uninterrupted indexing time to resume. Oversized files are skipped. Failed parts alternate with discovery instead of blocking later files. An empty batch does not claim that every source has been exhausted.

Supported scheduled sources are configured local Claude Code/Codex conversation directories and OpenCode databases. Uploaded documents remain explicit imports. Existing completed manual or scheduled parts are reused; original conversation files are never rewritten. Failed or stopped parts remain pending, with existing checkpoints and transaction backups.

The request allowance includes extraction, retries and refinement, and is also constrained by the current model budget. Source selection, privacy rules, source bytes, model identity and allowance are checked again before requests and publication. A changed input stops publication instead of acknowledging stale material.

**Disable** prevents future scheduled runs. **Stop current organization** cooperatively interrupts the active job, including a manual job, using its current job identity. Closing the settings panel does not stop background work. Server shutdown requests a cooperative stop; the next server session can reuse committed checkpoints.

Schedule configuration, deadlines and last outcomes live in the bounded atomic settings file under vault/.knowledge_schedule/. Discovery state and sealed preview metadata share that directory. The import center shows the shared active job; scheduling and manual organization use the same exclusive job reservation.

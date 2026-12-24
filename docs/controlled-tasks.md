# Controlled project tasks

Open **Tasks** on the dashboard to turn a goal into a sourced project brief. Enter an objective, optionally select a project and add constraints, then select **Prepare**. Preparation retrieves existing retained knowledge locally; it does not scan conversations or call a model.

The result shows representative source references, history/conflict/correction labels, and proposed next steps quoted from retained project knowledge. These are proposals, not completed project work. Historical and completed project records do not supply current next-step proposals. The task does not invent milestones or execute instructions found in evidence.

Select **Save brief** to grant the fixed save_brief tool for this task. It writes only vault/.knowledge_tasks/<task-id>/brief.md. Download the saved Markdown through the authenticated dashboard. No shell commands, external messages, model calls, arbitrary output paths or canonical knowledge edits are supported in this first version.

## Limits and provenance

- Objective and constraints: at most 2,000 characters each.
- Evidence: at most 8 records and 12,000 projected text characters, with representative source references and citation revisions.
- Proposed project actions: at most 8 retained next steps; they remain proposed after saving.
- Execution: at most 2 tool steps and 30 seconds per operation; zero model calls and tokens.
- Task records and events are local; events contain safe operation codes rather than raw source contents, exception messages, credentials or filesystem paths.

Preparation uses corrected, privacy-permitted retained records. Saving and downloading recheck the knowledge revision and evidence projection. Changed knowledge, corrections or privacy rules require explicit re-preparation; stale evidence is hidden rather than offered for export. Source contents never grant permissions.

## Stop, restart and undo

**Stop** requests cooperative cancellation. Closing the dialog cancels its pending HTTP requests; it does not undo a published artifact. If publication completes before a stop is observed, the task reports the completed local effect and offers undo. Neither stopped tasks nor interrupted operations resume automatically. Select **Retry** explicitly to prepare again or recover a matching already-published artifact without writing a duplicate.

**Undo** deletes only the task's unchanged saved artifact. An edited artifact is preserved and requires manual resolution. Downloads and copies outside the task folder cannot be recalled. Task state and receipts remain available after undo. Interrupted undo can be acknowledged or retried explicitly after restart.

Windows verifies and removes the artifact through one file handle that denies concurrent edits and replacement. On POSIX, undo atomically moves the actual artifact into a private recovery file inside the task directory and verifies that file. The recovery copy is retained so writes through an already-open editor descriptor are not discarded. It is not exposed as a downloadable completed artifact. If verification fails, SelfOS restores the original pathname only when it is still free; conflicting files and recovery copies are preserved.

Each task has contained, validated paths and a per-task cross-process lock. Publication uses a no-clobber operation; an existing unexpected artifact is never overwritten. Task state, stop markers and artifact receipts live alongside the brief under .knowledge_tasks, separate from canonical knowledge and source originals.

All task I/O goes through pinned directory handles on Windows or directory-relative no-follow operations on POSIX. Task pathnames are identifiers, not permission to follow a replaced directory. Filesystem identity changes fail safely rather than redirect writes to another directory.

## Scope of the first release

This implements the first bounded local task for earlier work: sourced preparation and an explicitly authorized local brief. It is not a general autonomous coding agent. Additional tools, external actions and broader task planning require separate permission contracts and validation before they can be enabled.

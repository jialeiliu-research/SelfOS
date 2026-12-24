# Harness adapter roadmap

This follows the earlier implementation. Conversation ingestion and model-provider support are separate capabilities: changing an API endpoint does not add a conversation reader.

## Implemented profiles

| Source | Admission and evidence |
|---|---|
| Claude Code / Codex | Existing explicitly selected JSONL folders and immutable source IDs. |
| OpenCode | Pinned v1.19.5 database projection and info/messages JSON exports; see [OpenCode ingestion](opencode-import.md). |
| DeepSeek Harness | Official pinned physical v4 JSONL/Zstandard logs, with explicit root/project/session selection; see [DeepSeek ingestion](deepseek-import.md). |
| Uploaded TXT/Markdown | Existing admitted immutable documents, with quoted/document provenance rather than guessed native conversation identity. |

## Next candidates

| Priority | Candidate | Evidence and next gate |
|---|---|---|
| 1 | Gemini CLI | Official [session-management documentation](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/session-management.md), checked 2026-11-16 (document blob c18dd1523df07a9792ef76bab7960c5914bfcd24), describes project-scoped automatic sessions under ~/.gemini/tmp/project-hash/chats, including prompts, responses, tools and reasoning. Pin the writer/schema and retention behavior, then prove original user attribution, stable IDs and deletion/recovery semantics before adding a native adapter. Not yet supported. |
| 2 | Aider | Its [history module](https://github.com/Aider-AI/aider/blob/main/aider/history.py), checked 2026-11-16 (blob 8d0bce7b35dfc4be2f87b7a1407ade0a64523674), parses Markdown chat history and creates model summaries. Continue using ordinary admitted Markdown as quoted evidence. A native reader first needs a pinned writer and a reliable distinction between original dialogue and rewritten summary, including verifiable message boundaries. Not yet a native adapter. |

Other tools should enter through a separate format investigation with official upstream references and demand from actual users. Candidate status never enables a directory, reads a personal session or claims compatibility.

## Shared contract

A native adapter owns typed source admission, bounded discovery and paging, immutable normalized identity, traceable copy locators, and fresh original resolution. The dispatch facade is selfos.sources.native_adapters; shared durable checkpoints are selfos.storage.harness_scans. A directory permission for one format must not silently authorize another.

Normalized records keep source, native session/message IDs, UTC timestamps, project context, user/assistant roles, redacted original text and provenance. Tool/runtime content and quoted/reconstructed messages cannot be promoted to human facts. Path copies must not change logical source IDs or compaction fingerprints. Source mutations invalidate cursors and must be detected before model calls and publication.

The shared pipeline remains responsible for configurable filtering, compaction, knowledge extraction/classification, consolidation, source checks, request budgets, stop/resume, canonical receipts and atomic backup/publication. Each reader reuses it without adding a second model extraction stage. Integration adds a typed UI option and dispatch hooks, not another classification engine.

Before advertising a profile, require representative isolated fixtures, unsupported/malformed/version-change cases, privacy-before-read tests, repeated-import deduplication, migration/source navigation, stop/undo/recovery, authenticated UI clicks, existing-source regression, installed-wheel resources and dependency checks, and complete default CI. Keep compatibility claims tied to the exact tested profile.

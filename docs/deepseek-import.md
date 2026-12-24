# DeepSeek Harness conversations

SelfOS supports the official [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness) physical v4 session logs at commit 39163dd30f703a79079e2d2446545cff3c453738. Conversation ingestion is independent of the model provider selected in Settings. Other distributions named DeepSeek and historical log formats are not assumed compatible.

## Choose a bounded source

From **Import sources → Manage sources**, choose **DeepSeek Harness folder**, enter the absolute directory used by your Harness installation, add it, and save the source selection. No universal default directory is assumed. Supported layouts are a log root containing project/session directories, one project directory containing sessions, or one session directory. Ordinary Claude Code/Codex directory permissions do not automatically enable DeepSeek.

Canonical files are session.v4.jsonl or session.v4.jsonl.zstd. Discovery selects the highest canonical numeric generation per session. An unsupported or malformed newest generation is reported without using an older generation. When both encodings exist, their decoded headers and events must agree. Original files are never modified.

**Local preview** reads at most two pages, each limited to two sessions and forty messages, and selects at most two sealed conversation parts. Preview makes no model calls. **Organize this sample** uses the existing twelve-request allowance, including retries and project refinement. Stop retains recoverable progress; resume the same preview to retain its remaining allowance. **Scan next page** creates another bounded preview; **New scan** archives previous progress and includes changed or appended input. Scheduling is off by default and must explicitly select these sources.

## What becomes knowledge

The reader preserves original append-origin human messages (user/message with source.kind=user) and eligible append-origin assistant text as assistant context. Injected user-role content, system/developer/tool events, model attempts, surface replacements, compaction summaries and inherited seed prefixes do not become new human facts. Existing redaction and filtering run before the existing summarizer/refiner. No additional model extraction step is introduced.

Logical source IDs bind native session/message IDs, project context, UTC creation time, role, provenance and normalized text digest. Physical roots and generation filenames are copy locators rather than identity. Compact slices retain their original source identity. Each model boundary, publication and original-source view verifies a permitted unchanged original. Verification shares reads within one request and rechecks the catalog before returning; later requests perform fresh reads.

## Limits and recovery

| Boundary | Limit and behavior |
|---|---|
| Directory discovery | At most 2,000 directory entries per page, with automatic continuation. The retained catalog allows 20,000 relevant paths and 4 MiB of metadata; excess refuses before importing messages. |
| Log decoding | 8 MiB physical and decoded bytes; 20,000 event rows; 256 text blocks and 256 KiB per message. Oversized logs are diagnosed rather than truncated. |
| Zstandard | At most 256 independent, complete, checksummed, dictionary-free frames with an 8 MiB window. Torn or corrupt compressed frames refuse. |
| Raw JSONL | An incomplete final line is omitted with a diagnostic. Corrupt committed rows, duplicate keys, non-finite numbers and broken sequences refuse the log. |
| Original verification | At most 20 roots and 100 sessions per request; larger requests refuse. No cross-request source cache. |
| Local checkpoints | Existing 8 MiB per checkpoint and 128 MiB aggregate staging limits. Pending sealed parts are replayed before new source reads. |
| Retained-knowledge rebuild | Existing 2,000-message/8 MiB replay allowance; excess stops before replacing canonical knowledge. Originals are verified as one request-local batch. |

Discovery uses a bounded live iterator cache. If the server restarts before discovery finishes, the next page restarts metadata discovery; no message positions have advanced yet. Once discovery finishes, pages reuse the sealed catalog and verify directory/file metadata without re-enumerating the whole tree. Directory or generation changes invalidate the snapshot. At most 50,000 logical message identities are retained for cross-page deduplication, with up to eight candidate copy locators per message; each locator must pass fresh original-event verification before use as evidence. Project IDs describe the producer's working directory without inspecting local Git metadata. Event sequence determines conversation order; original wall-clock timestamps remain unchanged.

Progress uses vault/.knowledge_harness_scans/, previews use vault/.knowledge_harness/previews/, and canonical knowledge retains source locators and recoverable backups. Restoring knowledge requeues inputs when canonical completion receipts no longer match.

Portable exports retain metadata rather than bundling external Harness logs. Foreign paths remain unresolved and are never enabled or opened automatically. Select a corresponding local copy explicitly to restore source access; only unchanged permitted copies remain verified. Moving project directories can change project identity; use project aliases for application grouping rather than rewriting original evidence.

Only v4 is supported initially. v0–v3 and newer generations require separate migration/format verification; do not rename a file to bypass the version check.

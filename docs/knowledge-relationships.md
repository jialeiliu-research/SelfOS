# Knowledge connections

Open a knowledge record to see **Related knowledge**. A related record opens in
the same detail dialog; **Previous record** returns through your browsing trail.
The top-right X dismisses the dialog.

Connections retain their origin:

- **Shared context** identifies an original source or project in common. It does
  not establish causation or prove that an experience was reused.
- **Added by you** records an explicit related-topic, derived-from or may-apply-to
  link, with an optional explanation.
- **Model suggestion · unverified** requires an explicit **Suggest connections**
  action. Acceptance keeps its model origin and unverified label.

Use **Choose a record** to search permitted records and add a connection. Accept
or reject suggestions, remove connections, or undo a preceding action. Undo
dependent review actions first. Rejected/removed links are not silently recreated
by a later model suggestion.

## Identity, recovery and privacy

Connections follow exact record versions, explicit correction/merge lineage and
justified project aliases. Similar wording alone does not reassign a link.
Deleted, unavailable or ambiguous endpoints are shown explicitly. A connection
whose endpoints merge into the same record is marked collapsed.

The immutable action ledger is vault/.knowledge_relationships.json. Changes
use the canonical knowledge transaction, audit and backup boundary. Restoring a
transaction restores its relationship changes together with canonical data.
Portable migration includes validated relationship metadata and filters excluded
endpoints. Privacy-hidden connections are omitted entirely, including counts and
pagination. Permitted deleted or missing records retain explicit recovery states.
Privacy exclusions never turn an ambiguous lineage into a verified replacement.

An audit/backup export is refused when historical bytes could restore excluded
relationship explanations. Export current knowledge with backups disabled and
audit history set to **none** instead. Editing privacy rules invalidates any
prepared download immediately.

## Bounded suggestions

One explicit request selects at most 20 permitted retained records and 12,000
characters of titles/summaries. Short aliases are mapped to sealed server-side
IDs; the model may propose at most five links from the selected record. Invalid,
self, foreign or duplicate references publish nothing. No additional extraction
pass runs during imports or ordinary browsing.

The request has a durable one-call allowance and records provider-reported tokens.
Refresh/remount retries reuse the request identity. A canonical publication receipt
recovers a response interrupted after saving. Failed/interrupted generation is not
automatically regenerated; a new request requires another explicit action.
Local request journals live under vault/.knowledge_relationship_requests/ and
usage journals under vault/.knowledge_usage/; these transient request journals
are not portable canonical knowledge.

Canonical data, corrections, relationship history, source/privacy rules and full
model settings are checked again before publication. Original file signatures and
native source verification guard changes during generation. Uploaded-document
verification is limited to 32 MiB per request, and each candidate record is limited
to 256 source anchors. Larger evidence sets must be narrowed before suggesting.

Limits: 2 MiB relationship ledger, 5,000 actions, 400-character explanations,
20-item relationship pages (maximum 100). Existing manual facts and source files
are preserved. Tests use synthetic knowledge and loopback providers.

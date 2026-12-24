# Publication and privacy rules

Allowed: application source, reusable documentation, meaningful regression tests and synthetic examples.

Excluded: personal/company conversations, vaults, memory exports, customer data, credentials, workstation identifiers, original screenshots, runtime logs, private benchmarks, brainstorming and intermediate investigation records. Ignoring a file in Git is not approval to publish it.

Review source provenance and licenses. Run regression checks and scan full Git history. Verify the destination account and repository; maintainers use scoped personal identity and authentication. Publish through pull requests after required checks. Never bypass hooks to resolve a rejection.

Scanners detect selected credential formats and file categories. Human review remains necessary for arbitrary secrets, proprietary material and privacy in text/images. Revoke exposed credentials first: deleting a file does not clear history or caches. Synthetic tests do not establish correctness for every private conversation or provider.

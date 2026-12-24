# Security policy

Report vulnerabilities through GitHub Security → Report a vulnerability. Do not post credentials, personal conversations, private paths or exploit details in public issues. Include the affected version and a minimal synthetic reproduction. No response-time guarantee is offered.

Security fixes target the latest main branch and current release. SelfOS is a local application, not a secure multi-user hosting service. Keep it bound to loopback and keep account controls enabled.

Local storage does not imply encryption at rest. Model-backed operations send selected context to your configured provider. Exclusion does not erase local backups or recall provider-side data. Logs, exports and screenshots may contain sensitive data. Privacy filtering and secret scanning are safeguards with limits.

CI scans complete Git history. Required checks and pull requests protect main; force pushes and branch deletion are disabled. Dependabot and CodeQL support dependency and code review.

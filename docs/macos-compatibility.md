# macOS compatibility

The optional macOS workflow covers Apple Silicon and Intel with Python 3.10 and 3.12. Pull requests opt in with the ci:macos label; maintainers can also run the workflow manually. It includes regressions, installed-package checks, Chromium and WebKit fixtures.

Read the actual run for the public revision before claiming support. Hosted runners are not physical-user machines. Other OS/Python versions, Keychain integration, real provider behavior, sleep/wake and filesystem permissions on a personal Mac need separate checks.

Use [physical Mac validation](physical-mac-validation.md) for an explicit checklist. Historical private CI records are not linked or treated as evidence for this release.

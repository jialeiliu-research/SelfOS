# Contributing

Use synthetic conversations, names and paths. Do not include personal vaults, company material, credentials, real logs, screenshots from private inputs, or intermediate investigation notes.

Use Python 3.10 or newer in an isolated virtual environment.

```sh
python -m pip install -e . -r requirements-dev.txt
python -m pytest --check-tier-inventory -m "not integration and not browser" -q
python tools/test_publication_guard.py
python tools/publication_guard.py --history HEAD
```

Optional local hooks: `git config core.hooksPath .githooks`. Hooks can be bypassed; server-side required checks remain necessary. Maintainer publication also uses a separate personal-account identity and credential policy.

Pull requests should explain the behavior change, use synthetic reproductions, and report checks actually run and limitations. Contributors retain ownership of their work and license contributions under MIT. Discuss technical claims respectfully and do not disclose another person’s private information. Use the private channel in SECURITY.md for vulnerabilities.

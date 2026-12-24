# SelfOS

[中文](README.zh-CN.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

SelfOS turns selected local AI conversations into a browsable personal knowledge workspace. You choose sources, preview a bounded sample, and explicitly start processing. Source references, checkpoints and account controls support review and recovery.

- Import supported conversation sources and admitted documents.
- Browse, search and inspect source-linked knowledge.
- Apply source exclusions before configured model-backed operations.
- Track checkpoints and recover interrupted work.

It is a local Python application, not an autonomous agent host or a cloud service. Model-backed operations require your own provider configuration and may send selected context to that provider.

Requires Python 3.10 or later.

```sh
python -m venv .venv
# Activate the environment using the command for your shell.
python -m pip install -e .
python -m selfos serve --root ./my-selfos --port 7070
```

Open http://127.0.0.1:7070 and follow account and source setup. Start with an empty directory, not a personal archive. Opening the UI does not authorize processing all history. See [first-run onboarding](docs/first-run-onboarding.md).

Development:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest --check-tier-inventory -m "not integration and not browser" -q
python tools/test_publication_guard.py
python tools/publication_guard.py --history HEAD
```

See [architecture](docs/backend-architecture.md), [import and recovery](docs/knowledge-import.md), [model settings](docs/model-settings.md), [privacy](docs/privacy-migration.md) and [testing](docs/testing.md). [Synthetic examples](examples/synthetic/README.md) contain invented data only.

Required CI checks fast unit/contract tests and publication safety. Separate scheduled/manual workflows cover heavy integration and native browsers. A passing fast job does not establish optional checks or correctness with every external provider.

Local storage is not encryption at rest. Local vaults, credentials, model configuration and runtime records must remain untracked. See [publication policy](docs/PUBLICATION-POLICY.md). MIT licensed; see [LICENSE](LICENSE).

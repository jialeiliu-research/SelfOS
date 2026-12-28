# SelfOS

[中文](README.zh-CN.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

SelfOS turns selected AI conversations and documents into a local, source-linked knowledge workspace. Choose sources, preview a small sample, and explicitly start model-backed processing. Browse the resulting knowledge and read the originals behind it.

*Screenshots show the real interface with invented data and simulated API responses, not a live model run.*

## See what you can do

### Select conversations and documents

The import center brings conversation sources, uploaded originals, processing status and saved work into one view. Preview a bounded sample before organizing it. Source exclusions help control the context used by configured model-backed operations.

![Import center with invented garden-planner sources and a document](docs/images/import-center.png)

*Select sources and inspect processing state and saved work.*

### Browse and search knowledge

Search your knowledge, filter by category, project, source or date, and inspect a record's decisions, blockers and next steps.

![Knowledge search showing an invented balcony garden project](docs/images/knowledge-search.png)

*Find a project and inspect its decisions, blockers and next steps.*

### Follow a record back to its source

Open a knowledge record and read the original source alongside it. Source references let you review the evidence behind a summary.

![Knowledge details with the original invented garden planning note](docs/images/knowledge-source.png)

*Read the source behind a knowledge record.*

### Start processing explicitly and recover saved work

Model-backed organization requires your own provider configuration. You choose a preview and explicitly start processing; selected context may be sent to that provider. Checkpoints and saved operation state support inspection and recovery after interruptions. See [import and recovery](docs/knowledge-import.md) and [model settings](docs/model-settings.md).

## Quick start

Requires Python 3.10 or later.

    git clone https://github.com/jialeiliu-research/SelfOS.git
    cd SelfOS
    python -m venv .venv

On Windows (PowerShell):

    .venv/Scripts/python.exe -m pip install -e .
    .venv/Scripts/python.exe -m selfos serve --root ./my-selfos --port 7070

On macOS or Linux:

    .venv/bin/python -m pip install -e .
    .venv/bin/python -m selfos serve --root ./my-selfos --port 7070

Open http://127.0.0.1:7070 and follow account and source setup. Start with an empty directory and a small sample. See [first-run onboarding](docs/first-run-onboarding.md) and [invented examples](examples/synthetic/README.md).

## Development and verification

    python -m pip install -r requirements-dev.txt
    python -m pytest --check-tier-inventory -m "not integration and not browser" -q
    python tools/test_publication_guard.py
    python tools/publication_guard.py --history HEAD

Required CI checks fast unit/contract tests and publication safety. Separate scheduled/manual workflows cover heavy integration and native browsers. See [testing](docs/testing.md) and [architecture](docs/backend-architecture.md).

To reproduce screenshots, install Playwright in a development environment and run:

    python tools/demo_screenshots.py --chrome "/path/to/chrome"

The generator intercepts every browser request, uses a temporary empty vault, and writes PNGs plus a SHA256 inventory to docs/images/. It captures the packaged UI and strips image metadata.

## Privacy and scope

SelfOS is a local Python application. Local storage is not encryption at rest. Keep vaults, credentials, model configuration and runtime records untracked. See [privacy](docs/privacy-migration.md) and [publication policy](docs/PUBLICATION-POLICY.md). Model behavior depends on the configured provider. The screenshots are interface demonstrations, not model-quality or recovery benchmarks.

MIT licensed; see [LICENSE](LICENSE).

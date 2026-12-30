# SelfOS

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[中文](README.zh-CN.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

SelfOS turns selected AI conversations and documents into a local, source-linked knowledge workspace. Choose sources, preview a small sample, and explicitly start model-backed processing. Browse the resulting knowledge and read the originals behind it.

![SelfOS homepage with an empty local knowledge workspace](docs/images/homepage.png)

*The homepage shows the initial empty state. The examples below use invented data and simulated API responses, not a live model run.*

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

Requires Python 3.10 or later. The React interface also requires Node.js 22 or later to build from source. A Python-only checkout retains the classic interface.

    git clone https://github.com/jialeiliu-research/SelfOS.git
    cd SelfOS
    cd frontend
    npm ci
    npm run build
    cd ..
    python -m venv .venv

On Windows (PowerShell):

    .venv/Scripts/python.exe -m pip install -e .
    .venv/Scripts/python.exe -m selfos serve --root ./my-selfos --port 7070

On macOS or Linux:

    .venv/bin/python -m pip install -e .
    .venv/bin/python -m selfos serve --root ./my-selfos --port 7070

Open http://127.0.0.1:7070 and follow account and source setup. Start with an empty directory and a small sample. See [first-run onboarding](docs/first-run-onboarding.md) and [invented examples](examples/synthetic/README.md).

Keep the terminal open while using SelfOS; press Ctrl+C there to stop it. Add `--no-browser` to start without opening a browser. If port 7070 is occupied, choose another `--port` and open the address printed by the server; `--port 0` chooses an available port. SelfOS supports a single-user local deployment on loopback, not a public hosted service.

The first login sets a password of at least 12 characters. Credentials are shared by SelfOS instances under the same OS account, independently of `--root`; a new vault does not create a separate account. Keep your data directory when upgrading, and use the same absolute `--root` on every restart. For password recovery, run `python -m selfos auth reset --root /path/to/my-selfos` with the same virtual-environment Python as the server. See [authentication](docs/authentication.md).

## Development and verification

The workspace uses React for search/detail, chat, model settings, imports, timelines, corrections, relationships, operation history, scheduling, privacy/migration, recovery, documents, native sources, diagnostics and life overview. Open **Tools** from the homepage; record-specific actions are in knowledge details. Build the frontend before packaging Python wheels or the desktop backend. See [frontend development](frontend/README.md).

    python -m pip install -e . -r requirements-dev.txt
    python -m pytest --check-tier-inventory -m "not integration and not browser" -q
    python tools/test_publication_guard.py
    python tools/publication_guard.py --history HEAD

Required CI checks fast unit/contract tests and publication safety. Separate scheduled/manual workflows cover heavy integration and native browsers. See [testing](docs/testing.md) and [architecture](docs/backend-architecture.md).
Use the virtual-environment Python from the quick start for these commands as well.

To reproduce screenshots, install Playwright in a development environment and run:

    python tools/demo_screenshots.py --chrome "/path/to/chrome"

The generator intercepts every browser request, uses a temporary empty vault, and writes PNGs plus a SHA256 inventory to docs/images/. It captures the packaged UI and strips image metadata.

## Privacy and scope

SelfOS is a local Python application. Local storage is not encryption at rest. Keep vaults, credentials, model configuration and runtime records untracked. See [privacy](docs/privacy-migration.md) and [publication policy](docs/PUBLICATION-POLICY.md). Model behavior depends on the configured provider. The screenshots are interface demonstrations, not model-quality or recovery benchmarks.

MIT licensed; see [LICENSE](LICENSE).

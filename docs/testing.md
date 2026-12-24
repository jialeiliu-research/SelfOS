# Testing

Use an isolated Python environment and install development dependencies.

    python -m pip install -e . -r requirements-dev.txt
    python -m pytest --check-tier-inventory -m "not integration and not browser" -q
    python tools/test_publication_guard.py
    python tools/publication_guard.py --history HEAD

The default tier covers fast unit and contract tests. Integration tests exercise real loopback HTTP and process boundaries. Native Chromium/Playwright tests use the browser tier. A deselected test is not a passing test.

Run heavier checks explicitly:

    python -m pytest --check-tier-inventory -m "not browser" -q
    python -m pytest --full -q

Native tests require their documented browser executable and optional Playwright dependencies. They use synthetic inputs; do not point them at your personal archives. Nightly and manually triggered workflows provide additional integration/browser coverage.

The inventory checks that baseline cases remain collected with their intended tiers. Current CI runs provide evidence for this public revision; old private-workspace test counts and artifacts are not release evidence.

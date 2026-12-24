# Frontend integration validation

Use synthetic fixtures to verify the current checkout or an independently installed wheel. This optional suite does not run with every fast unit check.

    python -m pip install playwright
    python -m playwright install chromium
    python tests/browser/frontend_integration.py --browser /absolute/path/to/chromium --output /absolute/path/to/results

The executable and output paths are explicit. Keep generated screenshots and reports outside Git. Do not use personal conversations or provider credentials.

The suite exercises access protection, language switching, desktop/mobile layouts, source browsing, import checkpoints and stop/resume. Fixture-based provider responses do not prove real-model correctness. Record the revision and actual browser/environment for each run; do not reuse historical private reports as release evidence.

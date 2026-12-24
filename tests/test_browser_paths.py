from pathlib import Path


def test_explicit_chromium_path_is_used_on_any_platform(monkeypatch, tmp_path):
    from tests.browser_paths import chromium_path
    selected = tmp_path / 'browser with spaces' / 'chrome'
    monkeypatch.setenv('SELFOS_CHROME', str(selected))
    assert chromium_path() == selected


def test_existing_windows_default_is_preserved(monkeypatch):
    from tests.browser_paths import chromium_path
    monkeypatch.delenv('SELFOS_CHROME', raising=False)
    assert chromium_path() == Path('C:/Program Files/Google/Chrome/Application/chrome.exe')

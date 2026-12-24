from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def workflow(name):
    path = ROOT / '.github/workflows' / name
    assert path.exists(), 'Scheduled heavy test workflow is missing'
    return yaml.safe_load(path.read_text(encoding='utf-8'))


def events(config):
    return config.get('on', config.get(True))


def test_heavy_tests_only_run_nightly_or_on_manual_request():
    config = workflow('nightly-tests.yml')
    triggers = events(config)
    assert set(triggers) == {'schedule', 'workflow_dispatch'}
    assert triggers['schedule'] == [{'cron': '0 18 * * *'}]
    assert config['permissions'] == {'contents': 'read'}


def test_pr_required_check_preserves_name_and_selects_fast_tier():
    config = workflow('tests.yml')
    assert 'pull_request' in events(config)
    unit = config['jobs']['unit']
    assert unit['name'] == 'Unit tests'
    commands = '\n'.join(step.get('run', '') for step in unit['steps'])
    assert '-m "not integration and not browser"' in commands


def test_nightly_keeps_full_nonbrowser_and_explicit_native_coverage():
    config = workflow('nightly-tests.yml')
    integration = config['jobs']['integration']
    assert set(integration['strategy']['matrix']['os']) == {'ubuntu-latest', 'windows-latest'}
    runs = '\n'.join(step.get('run', '') for step in integration['steps'])
    assert '-m "not browser"' in runs
    browser = config['jobs']['browser']
    commands = '\n'.join(step.get('run', '') for step in browser['steps'])
    assert '-m browser' in commands
    assert 'playwright install --with-deps chromium' in commands
    assert 'check_browser_report.py' in commands
    for job in (integration, browser):
        uploads = [step for step in job['steps'] if step.get('uses', '').startswith('actions/upload-artifact@')]
        assert uploads and all(step.get('if') == 'always()' for step in uploads)

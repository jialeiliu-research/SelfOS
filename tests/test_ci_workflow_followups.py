from tests.test_ci_test_scheduling import workflow


def test_native_upload_uses_same_installed_chromium_path():
    steps = workflow('nightly-tests.yml')['jobs']['browser']['steps']
    commands = chr(10).join(step.get('run', '') for step in steps)
    assert "output.write('SELFOS_CHROMIUM=' + executable" in commands


def test_macos_explicitly_preserves_full_regressions():
    config = workflow('macos-compatibility.yml')
    commands = chr(10).join(step.get('run', '') for job in config['jobs'].values() for step in job['steps'])
    assert 'python -m pytest --full' in commands


def test_real_loopback_workload_cases_are_integration():
    from tests.tiers import classify
    from tests import test_workload_run
    assert classify(test_workload_run.test_budget_exhaustion_preserves_canonical_state_and_resume_keeps_quota) == 'integration'
    assert classify(test_workload_run.test_existing_provider_callbacks_cannot_bypass_transport_allowance) == 'integration'

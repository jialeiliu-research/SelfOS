"""Execution tiers preserve coverage and classify actual test boundaries."""
import pytest

@pytest.mark.parametrize('arguments,selected', [
    ([], ['test_fast']),
    (['--full'], ['test_fast', 'test_http', 'test_native']),
    (['-m', 'integration'], ['test_http']),
    (['-m', 'not browser'], ['test_fast', 'test_http']),
    (['-m', 'browser'], ['test_native']),
    (['--full', '-m', 'browser'], ['test_native']),
    (['-m', ''], ['test_fast', 'test_http', 'test_native']),
])
def test_default_and_explicit_selection_at_collection_time(pytester, arguments, selected):
    pytester.makeini('[pytest]\nmarkers =\n    integration\n    browser\n')
    pytester.makeconftest('from tests.tier_plugin import pytest_addoption, pytest_configure')
    pytester.makepyfile(test_selection='''
        import pytest
        def test_fast():
            raise AssertionError('collection must not execute tests')
        @pytest.mark.integration
        def test_http():
            raise AssertionError('collection must not execute tests')
        @pytest.mark.browser
        def test_native():
            raise AssertionError('collection must not execute tests')
    ''')
    result = pytester.runpytest('--collect-only', '-q', *arguments)
    assert result.ret == 0
    actual = [line.split('::')[-1] for line in result.outlines if line.startswith('test_selection.py::')]
    assert actual == selected


@pytest.mark.parametrize('module,name,expected', [
    ('test_upload_browser', 'test_upload_picker_has_native_input_and_distinct_cancel_and_organize_controls', 'fast'),
    ('test_upload_browser', 'test_picker_drop_cancel_locale_and_selected_organization_in_chromium', 'browser'),
    ('test_browser_interfaces_chromium', 'test_fixture_accepts_remount_connection_burst_before_dispatch', 'integration'),
    ('test_browser_interfaces_chromium', 'test_refreshed_native_dashboard_every_owner_and_accessible_workflows', 'browser'),
    ('test_browser_lifecycle', 'test_browser_lifecycle_preflight_repeat_delivery_and_cleanup', 'fast'),
    ('test_model_settings_browser', 'test_model_form_cannot_edit_or_submit_before_saved_configuration_loads', 'fast'),
])
def test_mixed_modules_and_node_runtime_keep_correct_tier(module, name, expected):
    import importlib
    from tests.tiers import classify
    function = getattr(importlib.import_module('tests.' + module), name)
    assert classify(function) == expected


def test_imported_auth_fixture_marks_its_consumer():
    from tests.tiers import classify
    from tests.test_auth_life_routes import test_life_page_is_protected_and_uses_current_dashboard
    from tests.test_auth_http import http
    assert classify(test_life_page_is_protected_and_uses_current_dashboard, fixtures=[http]) == 'integration'


def test_new_ordinary_test_defaults_to_fast():
    from tests.tiers import classify
    def ordinary():
        assert 2 + 2 == 4
    assert classify(ordinary) == 'fast'


def test_new_heavy_helper_requires_explicit_classification():
    from tests.tiers import classify, UnclassifiedHeavyTest
    def helper():
        import subprocess
        import sys
        subprocess.run([sys.executable, '-c', 'pass'])
    def future_test():
        helper()
    with pytest.raises(UnclassifiedHeavyTest, match='subprocess'):
        classify(future_test)
    assert classify(future_test, explicit=['integration']) == 'integration'


def test_new_browser_cannot_be_hidden_by_integration_marker():
    from tests.tiers import classify, UnclassifiedHeavyTest
    def future_test():
        from chromium_fixture import run_chromium
        run_chromium(None, None, None)
    with pytest.raises(UnclassifiedHeavyTest, match='browser'):
        classify(future_test, explicit=['integration'])
    assert classify(future_test, explicit=['browser']) == 'browser'


def test_inventory_allows_additions_but_rejects_lost_cases_or_tier_changes():
    from tests.tiers import validate_inventory
    baseline = {'old.py::test_a[p1]': 'fast', 'old.py::test_a[p2]': 'integration'}
    validate_inventory(baseline, {**baseline, 'new.py::test_new': 'fast'})
    with pytest.raises(ValueError, match='missing'):
        validate_inventory(baseline, {'old.py::test_a[p1]': 'fast'})
    with pytest.raises(ValueError, match='tier'):
        validate_inventory(baseline, {key: 'fast' for key in baseline})


def test_inventory_relocation_preserves_each_parameter_case():
    from tests.tiers import validate_inventory
    baseline = {'old.py::test_a[p1]': 'fast', 'old.py::test_a[p2]': 'fast'}
    moved = {'new.py::test_b[p1]': 'fast', 'new.py::test_b[p2]': 'fast'}
    relocations = dict(zip(baseline, moved))
    validate_inventory(baseline, moved, relocations)
    with pytest.raises(ValueError, match='one-to-one'):
        validate_inventory(baseline, moved, {key: 'new.py::test_b[p1]' for key in baseline})


def test_bound_method_heavy_boundary_requires_metadata():
    from tests.tiers import classify, UnclassifiedHeavyTest
    class FutureCase:
        def heavy(self):
            import subprocess
            import sys
            subprocess.run([sys.executable, '-c', 'pass'])
    with pytest.raises(UnclassifiedHeavyTest, match='subprocess'):
        classify(FutureCase().heavy)
    assert classify(FutureCase().heavy, explicit=['integration']) == 'integration'


@pytest.mark.parametrize('entry', [
    {'tier': 'integation', 'reason': 'typo must not admit heavy work'},
    {'tier': 'fast', 'reason': ''},
    {'tier': 'browser'},
    'integration',
])
def test_invalid_registry_cannot_silently_default_to_fast(monkeypatch, tmp_path, entry):
    import json
    from tests import tiers
    path = tmp_path / 'registry.json'
    path.write_text(json.dumps({'tests/future.py::test_future': entry}), encoding='utf-8')
    try:
        with monkeypatch.context() as patch:
            patch.setattr(tiers, 'REGISTRY_PATH', path)
            tiers.registry.cache_clear()
            with pytest.raises(ValueError, match='tier registry'):
                tiers.registry()
    finally:
        tiers.registry.cache_clear()


def test_environment_marker_expression_overrides_fast_default(pytester, monkeypatch):
    pytester.makeini('[pytest]\nmarkers =\n    integration\n    browser\n')
    pytester.makeconftest('from tests.tier_plugin import pytest_addoption, pytest_configure')
    pytester.makepyfile(test_selection='''
        import pytest
        def test_fast(): pass
        @pytest.mark.integration
        def test_http(): pass
    ''')
    monkeypatch.setenv('PYTEST_ADDOPTS', '-m integration')
    result = pytester.runpytest('--collect-only', '-q')
    assert result.ret == 0
    selected = [line for line in result.outlines if line.startswith('test_selection.py::')]
    assert selected == ['test_selection.py::test_http']


def test_empty_environment_marker_expression_explicitly_selects_all_tiers(pytester, monkeypatch):
    pytester.makeini('[pytest]\nmarkers =\n    integration\n    browser\n')
    pytester.makeconftest('from tests.tier_plugin import pytest_addoption, pytest_configure')
    pytester.makepyfile(test_selection='''
        import pytest
        def test_fast(): pass
        @pytest.mark.integration
        def test_http(): pass
    ''')
    monkeypatch.setenv('PYTEST_ADDOPTS', '-m ""')
    result = pytester.runpytest('--collect-only', '-q')
    assert result.ret == 0
    selected = [line for line in result.outlines if line.startswith('test_selection.py::')]
    assert selected == ['test_selection.py::test_fast', 'test_selection.py::test_http']


@pytest.mark.parametrize('value', ['x' * 101, b'x' * 101, chr(0xd800) * 101], ids=['text', 'bytes', 'surrogates'])
def test_long_parameter_ids_are_stable_and_bounded(value):
    from tests.tiers import stable_parameter_id
    identity = stable_parameter_id(value, 'payload')
    assert identity == stable_parameter_id(value, 'payload')
    assert identity.startswith('payload-') and len(identity) < 100


def test_parameter_ids_preserve_short_defaults_and_distinguish_values():
    from tests.tiers import stable_parameter_id
    assert stable_parameter_id('x' * 100, 'payload') is None
    assert stable_parameter_id(b'x' * 100, 'payload') is None
    assert stable_parameter_id(None, 'payload') is None
    assert len({stable_parameter_id('x' * 101, 'payload'), stable_parameter_id(b'x' * 101, 'payload'),
                stable_parameter_id('y' * 101, 'payload'), stable_parameter_id('x' * 101, 'other')}) == 4


def test_collection_uses_project_long_ids_instead_of_pytest_version_defaults(pytester):
    from tests.tiers import stable_parameter_id
    pytester.makeconftest('from tests.tier_plugin import pytest_make_parametrize_id')
    pytester.makepyfile(test_selection='''
        import pytest
        @pytest.mark.parametrize('payload', ['x' * 101])
        def test_retained(payload): pass
    ''')
    result = pytester.runpytest('--collect-only', '-q')
    result.assert_outcomes()
    assert 'test_selection.py::test_retained[' + stable_parameter_id('x' * 101, 'payload') + ']' in result.outlines


def test_inventory_error_does_not_dump_giant_parameter_payload():
    from tests.tiers import validate_inventory
    identity = 'tests/old.py::test_bulk[' + 'x' * 20000 + ']'
    with pytest.raises(ValueError, match='missing') as error:
        validate_inventory({identity: 'fast'}, {})
    assert len(str(error.value)) < 300
    assert 'tests/old.py::test_bulk' in str(error.value)
    assert 'sha256' in str(error.value)

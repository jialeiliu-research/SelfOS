"""Root-loaded pytest tier options and pre-deselection coverage checks."""
import inspect
import json
import os
import shlex
from pathlib import Path
import pytest
from tests.tiers import classify, validate_inventory, is_test_callable, stable_parameter_id

ROOT = Path(__file__).resolve().parents[1]


def pytest_make_parametrize_id(config, val, argname):
    return stable_parameter_id(val, argname)

def pytest_addoption(parser):
    group = parser.getgroup('selfos execution tiers')
    group.addoption('--tier-inventory', metavar='PATH', help='Write all collected node IDs and execution tiers before marker selection')
    group.addoption('--check-tier-inventory', action='store_true', help='Require all baseline node IDs and tiers in the complete collection')
    group.addoption('--full', action='store_true', help='Run all tiers unless an explicit -m expression selects a subset')

def pytest_configure(config):
    args = (*config.invocation_params.args, *config.getini('addopts'),
            *shlex.split(os.environ.get('PYTEST_ADDOPTS', '')))
    explicit = any(arg in ('-m', '--markexpr') or arg.startswith('--markexpr=')
                   or (arg.startswith('-m') and not arg.startswith('--')) for arg in args)
    if not config.getoption('--full') and not explicit and not config.option.markexpr:
        config.option.markexpr = 'not integration and not browser'

@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    inventory, problems = {}, []
    for item in items:
        fixtures = []
        for definitions in item._fixtureinfo.name2fixturedefs.values():
            for definition in definitions or ():
                if is_test_callable(definition.func):
                    fixtures.append(definition.func)
        explicit = [mark.name for mark in item.iter_markers() if mark.name in ('browser', 'integration')]
        try:
            tier = classify(item.obj, fixtures=fixtures, explicit=explicit)
        except ValueError as error:
            problems.append(str(error))
            continue
        if tier != 'fast':
            item.add_marker(getattr(pytest.mark, tier))
        inventory[item.nodeid] = tier
    if problems:
        raise pytest.UsageError('Add explicit tier metadata for these heavy tests:\n' + '\n'.join(sorted(set(problems))))
    output = config.getoption('--tier-inventory')
    if output:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({'cases': inventory}, indent=2) + '\n', encoding='utf-8')
    if config.getoption('--check-tier-inventory'):
        baseline = json.loads((ROOT / 'tests/tier_inventory.json').read_text(encoding='utf-8'))
        try:
            validate_inventory(baseline['cases'], inventory, baseline.get('relocations'))
        except ValueError as error:
            raise pytest.UsageError(str(error)) from error

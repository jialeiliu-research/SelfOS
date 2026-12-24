import importlib.util
from pathlib import Path

import pytest


def checker():
    path = Path(__file__).resolve().parents[1] / 'tools/check_browser_report.py'
    assert path.exists(), 'Native browser report gate is missing'
    spec = importlib.util.spec_from_file_location('native_report_gate', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check


def test_complete_native_execution_is_accepted(tmp_path):
    report = tmp_path / 'report.xml'
    report.write_text('<testsuites><testsuite><testcase name="a"/><testcase name="b"/></testsuite></testsuites>')
    assert checker()(report) == {'executed': 2, 'skipped': 0, 'failed': 0}


@pytest.mark.parametrize('body', ['', '<testcase><skipped message="Chrome missing"/></testcase>',
    '<testcase><failure message="click failed"/></testcase>', '<testcase><error/></testcase>'])
def test_incomplete_native_execution_is_rejected(tmp_path, body):
    report = tmp_path / 'report.xml'
    report.write_text('<testsuite>' + body + '</testsuite>')
    with pytest.raises(ValueError, match='Native browser coverage'):
        checker()(report)

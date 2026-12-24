"""A failed CDP close must not leave the dedicated benchmark browser running."""
import subprocess
from unittest.mock import Mock
import pytest
from benchmarks import dashboard_browser_compare as benchmark


@pytest.mark.parametrize('close_error', [subprocess.TimeoutExpired('node', 10), OSError('close unavailable')])
def test_failed_close_harness_still_reaps_owned_browser(tmp_path, monkeypatch, close_error):
    process = Mock(pid=12345)
    process.poll.return_value = None
    process.wait.side_effect = [subprocess.TimeoutExpired('chrome', 10), None]
    def run(command, **kwargs):
        if command[0] == 'synthetic-node':
            raise close_error
        return Mock(returncode=0)
    monkeypatch.setattr(benchmark.subprocess, 'run', run)
    benchmark.stop_browser(process, 'synthetic-node', 'http://127.0.0.1:1', tmp_path)
    process.kill.assert_called_once_with()
    assert process.wait.call_count == 2


def test_graceful_browser_exit_does_not_force_kill(tmp_path, monkeypatch):
    process = Mock(pid=12345)
    process.wait.return_value = 0
    monkeypatch.setattr(benchmark.subprocess, 'run', lambda *args, **kwargs: Mock(returncode=0))
    benchmark.stop_browser(process, 'synthetic-node', 'http://127.0.0.1:1', tmp_path)
    process.kill.assert_not_called()

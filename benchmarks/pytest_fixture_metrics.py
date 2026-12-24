"""Opt-in pytest phase/call-count evidence for the immutable HTML fixture audit."""
import json
import sys
import time
from pathlib import Path


def pytest_addoption(parser):
    parser.addoption('--fixture-metrics', help='Write synthetic dashboard fixture phase metrics')


def pytest_configure(config):
    target = config.getoption('--fixture-metrics')
    if target:
        config.pluginmanager.register(Metrics(config, Path(target)), 'dashboard-fixture-metrics')


class Metrics:
    def __init__(self, config, target):
        self.config, self.target = config, target
        self.calls = 0
        self.phases = {'setup': 0.0, 'call': 0.0, 'teardown': 0.0}
        self.outcomes, self.cases = {}, set()
        self.start = time.perf_counter()

    def pytest_sessionstart(self, session):
        sys.path.insert(0, str(Path(self.config.rootpath) / 'src'))
        from selfos.web.rendering import dashboard
        self.dashboard, self.original = dashboard, dashboard.generate_dashboard
        def counted(*args, **kwargs):
            self.calls += 1
            return self.original(*args, **kwargs)
        dashboard.generate_dashboard = counted

    def pytest_runtest_logreport(self, report):
        self.cases.add(report.nodeid)
        self.phases[report.when] += report.duration
        if report.when == 'call' or report.outcome != 'passed':
            self.outcomes[report.nodeid] = report.outcome

    def pytest_sessionfinish(self, session, exitstatus):
        self.dashboard.generate_dashboard = self.original
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text(json.dumps(dict(exitstatus=int(exitstatus), dashboard_generations=self.calls,
            elapsed_s=time.perf_counter()-self.start, phases_s=self.phases,
            cases=sorted(self.cases), outcomes=self.outcomes), indent=2)+'\n', encoding='utf-8')

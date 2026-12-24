"""Sequential paired pytest comparison of unchanged synthetic markup assertions."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ['tests/test_harvest.py::TestGenerateDashboard', 'tests/test_harvest.py::TestDashboardStagingUI']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 20:
        parser.error('Use 1..20 repetitions')
    roots = {'baseline': args.baseline.resolve(), 'optimized': ROOT}
    generator = 'src/selfos/web/rendering/dashboard.py'
    assert roots['baseline'].joinpath(generator).read_bytes() == ROOT.joinpath(generator).read_bytes(), 'Different product generator source'
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT / 'benchmarks') + os.pathsep + env.get('PYTHONPATH', '')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    captures = ROOT / '.superpowers/fixture-measurements'; captures.mkdir(parents=True, exist_ok=True)
    rows = {'baseline': [], 'optimized': []}
    for repeat in range(args.repeats + 1):
        order = ('baseline', 'optimized') if repeat % 2 == 0 else ('optimized', 'baseline')
        for mode in order:
            metrics = captures / f'{mode}-{repeat}.json'
            log = captures / f'{mode}-{repeat}.log'
            command = [sys.executable, '-X', 'utf8', '-m', 'pytest', '-p', 'pytest_fixture_metrics',
                '--fixture-metrics', str(metrics), '-q', '--tb=short', *CASES]
            with log.open('w', encoding='utf-8') as stream:
                result = subprocess.run(command, cwd=roots[mode], env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
            if result.returncode:
                raise RuntimeError('Fixture comparison failed: '+str(log))
            row = json.loads(metrics.read_text())
            assert len(row['cases']) == 14 and set(row['outcomes'].values()) == {'passed'}
            assert row['dashboard_generations'] == (12 if mode == 'baseline' else 5)
            if repeat: rows[mode].append(row)
            print(mode, repeat, row['dashboard_generations'], round(row['elapsed_s'], 3), row['phases_s'], flush=True)
    assert len({tuple(row['cases']) for values in rows.values() for row in values}) == 1
    results = {mode: {field: dict(median=statistics.median(values), p95=max(values), samples=values)
        for field, values in [('elapsed_s', [r['elapsed_s'] for r in runs]),
            *[(phase+'_s', [r['phases_s'][phase] for r in runs]) for phase in ('setup', 'call', 'teardown')]]}
        for mode, runs in rows.items()}
    report = dict(repeats=args.repeats, warmups_per_mode=1, python=platform.python_version(), platform=platform.platform(),
        commits={mode: subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip() for mode,root in roots.items()},
        test_source_hashes={mode:hashlib.sha256((root/'tests/test_harvest.py').read_bytes()).hexdigest() for mode,root in roots.items()},
        generator_sha256=hashlib.sha256((ROOT/generator).read_bytes()).hexdigest(),
        instrumentation_sha256=hashlib.sha256((ROOT/'benchmarks/pytest_fixture_metrics.py').read_bytes()).hexdigest(),
        samples=rows, results=results, scope='14 identical retained node IDs; immutable HTML fixtures versus independent generation. Sequential alternating paired order, one warmup per mode, no other local tests/builds. Three-sample p95 is max. Times include pytest configuration/collection and all test phases, excluding interpreter launch before pytest_configure. No personal data/model calls.')
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()

"""Compare complete status versus count projection on generated data."""
import argparse
import hashlib
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT)]
from benchmarks.read_index_workload import make_workload
from selfos.app import knowledge_status as status
from selfos.storage.settings import load_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    samples = {}
    with tempfile.TemporaryDirectory(prefix='selfos-summary-only-') as temporary:
        vault = Path(temporary)
        make_workload(vault, 1000)
        settings = load_settings(vault)
        for index in range(5):
            path = vault / '.knowledge_rebuild' / f'{index:024x}' / '.knowledge_pipeline.json'
            path.parent.mkdir(parents=True)
            cache = {str(index * 77 + n): 'fingerprint' for n in range(77)}
            path.write_text(json.dumps(dict(policy=settings, cache=cache, summaries=
                {key: dict(text='Generated summary ' * 250) for key in cache})), encoding='utf-8')
        expected = status.get_status(vault)
        projection = {key: expected[key] for key in ('counts', 'saved_checkpoints')}
        assert status.get_summary(vault) == projection
        sizes = dict(full_status_bytes=len(json.dumps(expected).encode()),
                     count_summary_bytes=len(json.dumps(projection).encode()))
        for phase in ('cold_application_caches', 'warm_application_caches'):
            rows = {'full_status': [], 'count_summary': []}
            for repeat in range(7):
                for name in (('full_status', 'count_summary') if repeat % 2 == 0 else ('count_summary', 'full_status')):
                    if phase.startswith('cold'):
                        status._COUNT_FILES.clear(); status._SUMMARY_COUNTS.clear()
                    started = time.perf_counter()
                    result = status.get_status(vault) if name == 'full_status' else status.get_summary(vault)
                    elapsed = (time.perf_counter() - started) * 1000
                    assert {key: result[key] for key in projection} == projection
                    rows[name].append(elapsed)
            samples[phase] = {name: dict(samples_ms=values, median_ms=statistics.median(values), p95_ms=max(values))
                              for name, values in rows.items()}
            print(phase, {name: round(value['median_ms'], 3) for name, value in samples[phase].items()}, flush=True)
    report = dict(python=platform.python_version(), platform=platform.platform(), records=1000, saved_parts=385,
                  payload_sizes=sizes, samples=samples, source_sha256=hashlib.sha256(
                      (ROOT / 'src/selfos/app/knowledge_status.py').read_bytes()).hexdigest(),
                  scope='Seven alternating paired in-process repetitions; projection equality outside timing. Cold means cleared application count caches, not cold OS disk caches. Warmup excluded. No HTTP/browser/auth latency, personal data or models. p95=max with seven samples. Detailed status includes orphan checkpoint validation; count summary excludes it.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()

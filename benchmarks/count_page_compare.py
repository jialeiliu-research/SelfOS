"""Sequential paired synthetic status/page measurements with response parity."""
import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT)]
from benchmarks.read_index_workload import make_workload
from selfos.app import library, knowledge_status
from selfos.storage.settings import load_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', default='c85cecc')
    parser.add_argument('--records', type=int, default=1000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    namespaces = {}
    hashes = {}
    for name in ('library', 'knowledge_status'):
        filename = 'src/selfos/app/' + name + '.py'
        source = subprocess.check_output(['git', 'show', args.baseline + ':' + filename], cwd=ROOT).decode('utf-8')
        namespace = {'__name__': 'baseline_' + name}
        exec(compile(source, filename, 'exec'), namespace)
        namespaces[name] = namespace
        hashes[filename] = dict(baseline=hashlib.sha256(source.encode()).hexdigest(),
                                optimized=hashlib.sha256((ROOT / filename).read_bytes()).hexdigest())
    samples = {}
    with tempfile.TemporaryDirectory(prefix='selfos-count-page-') as directory:
        vault = Path(directory)
        make_workload(vault, args.records)
        settings = load_settings(vault)
        for index in range(5):
            path = vault / '.knowledge_rebuild' / str(index) / '.knowledge_pipeline.json'
            path.parent.mkdir(parents=True)
            cache = {str(index * 77 + n): 'fingerprint' for n in range(77)}
            path.write_text(json.dumps(dict(policy=settings, cache=cache,
                summaries={key: dict(text='Synthetic summary ' * 250) for key in cache})), encoding='utf-8')
        scenarios = {
            'checkpoint_count': (lambda: len(namespaces['knowledge_status']['_saved_summaries'](vault, settings, lambda: False)),
                                 lambda: knowledge_status.saved_summary_count(vault, settings)),
            'first_page': (lambda: namespaces['library']['list_knowledge'](vault, limit=20),
                           lambda: library.list_knowledge(vault, limit=20)),
            'second_page': (lambda: namespaces['library']['list_knowledge'](vault, offset=20, limit=20),
                            lambda: library.list_knowledge(vault, offset=20, limit=20)),
            'ranked_search': (lambda: namespaces['library']['list_knowledge'](vault, query='engineering', limit=20),
                              lambda: library.list_knowledge(vault, query='engineering', limit=20))}
        for label, functions in scenarios.items():
            expected = functions[0]()
            assert functions[1]() == expected, label + ' warmup parity failed'
            rows = {'baseline': [], 'optimized': []}
            for repeat in range(7):
                for index in ((0, 1) if repeat % 2 == 0 else (1, 0)):
                    started = time.perf_counter()
                    result = functions[index]()
                    elapsed = (time.perf_counter() - started) * 1000
                    assert result == expected, label + ' parity failed'
                    rows['baseline' if index == 0 else 'optimized'].append(elapsed)
            samples[label] = {mode: dict(samples_ms=values, median_ms=statistics.median(values),
                                         p95_ms=max(values)) for mode, values in rows.items()}
            print(label, {mode: round(value['median_ms'], 3) for mode, value in samples[label].items()}, flush=True)
    report = dict(baseline=args.baseline, records=args.records, saved_parts=385, source_hashes=hashes,
                  python=platform.python_version(), platform=platform.platform(), samples=samples,
                  scope='Warm in-process application calls; one excluded warmup and seven alternating paired repetitions per scenario. Complete response equality checked outside timing. No HTTP/browser/auth latency, models or personal data. Cold view construction and count-index creation excluded. Seven-sample p95 is maximum. Default browsing scans for totals but retains only the requested page. Ranked search still scans and sorts matching candidates.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()

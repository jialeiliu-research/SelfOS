"""Profile project-option context using generated, source-permitted data only."""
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
from selfos.app import knowledge_qa as qa
from selfos.sources.selection import save_sources


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--records', type=int, default=1000)
    parser.add_argument('--repeats', type=int, default=7)
    parser.add_argument('--baseline-ref', default='286e800')
    args = parser.parse_args()
    if not 1 <= args.records <= 10000 or not 1 <= args.repeats <= 30:
        parser.error('Use 1..10000 records and 1..30 repetitions')
    phases = {'_state': 'corrected_state', 'model_state': 'privacy_filter',
              '_records': 'record_formatting', 'digest': 'snapshot_hash',
              'selection_hash': 'policy_check', 'load_sources': 'source_selection'}
    originals = {name: getattr(qa, name) for name in phases}
    previous = subprocess.check_output(['git','show',args.baseline_ref+':src/selfos/app/privacy.py'],cwd=ROOT).decode('utf-8')
    namespace = {'__name__': 'selfos_privacy_profile_baseline'}
    exec(compile(previous, '<trusted-git-privacy-baseline>', 'exec'), namespace)
    modes = {'baseline': namespace['model_state'], 'optimized': originals['model_state']}
    samples = {'baseline': [], 'optimized': []}
    with tempfile.TemporaryDirectory(prefix='selfos-chat-context-profile-') as directory:
        temporary = Path(directory)
        vault = make_workload(temporary / 'vault', args.records)
        sources = temporary / 'synthetic-sources'
        sources.mkdir()
        source = sources / 'session.jsonl'
        source.write_text('', encoding='utf-8')
        canonical = vault / '.knowledge_pipeline.json'
        state = json.loads(canonical.read_text(encoding='utf-8'))
        for row in state['sources'].values():
            row['path'] = str(source)
        canonical.write_text(json.dumps(state, sort_keys=True), encoding='utf-8')
        save_sources(vault, {'roots': [str(sources)], 'exclusions': []})
        expected = qa.question_context(vault)
        assert expected['projects'], 'Generated permitted projects must be visible'
        policy_state = qa._state(vault)
        selection = qa.load_sources(vault)
        assert modes['baseline'](policy_state,selection,vault)==modes['optimized'](policy_state,selection,vault)
        current = {}
        def timed(name, function):
            def call(*values, **options):
                started = time.perf_counter()
                try:
                    return function(*values, **options)
                finally:
                    current[phases[name]] += (time.perf_counter() - started) * 1000
            return call
        try:
            for name, function in originals.items():
                setattr(qa, name, timed(name, function))
            for repeat in range(args.repeats+1):
                for mode in (('baseline','optimized') if repeat%2==0 else ('optimized','baseline')):
                    qa.model_state = timed('model_state',modes[mode])
                    current = dict.fromkeys(phases.values(), 0.0)
                    started = time.perf_counter()
                    result = qa.question_context(vault)
                    current['total'] = (time.perf_counter() - started) * 1000
                    assert result == expected, 'Project option parity changed between samples'
                    if repeat:samples[mode].append(current)
        finally:
            for name, function in originals.items():
                setattr(qa, name, function)
        report = dict(complete=True, records=args.records, repeats=args.repeats,
            project_count=len(expected['projects']), samples_ms=samples,
            medians_ms={mode:{key:statistics.median(row[key] for row in rows) for key in rows[0]} for mode,rows in samples.items()},
            python=platform.python_version(), platform=platform.platform(),
            commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            source_sha256=hashlib.sha256((ROOT / 'src/selfos/app/knowledge_qa.py').read_bytes()).hexdigest(),
            privacy_sha256=hashlib.sha256((ROOT / 'src/selfos/app/privacy.py').read_bytes()).hexdigest(),
            baseline_ref=args.baseline_ref, baseline_privacy_sha256=hashlib.sha256(previous.encode()).hexdigest(),
            harness_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            input_sha256=hashlib.sha256(canonical.read_bytes()).hexdigest(),
            options_sha256=hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest(),
            scope='Seven paired in-process repetitions by default, alternating order and one excluded warmup pair. Only model_state changes, loaded from trusted baseline Git source versus current implementation. Inclusive phase times are not independent causal contributions. Same generated permitted state, exact filtered-state and project-option parity. No browser/HTTP timing, personal sources or paid models. Application and OS caches are not flushed.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report['medians_ms']), flush=True)


if __name__ == '__main__':
    main()

"""Synthetic file-read and markup conversion comparison; never imports conversations."""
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
sys.path.insert(0, str(ROOT / 'src'))
from selfos.web.rendering.dashboard import generate_dashboard
from selfos.web.rendering.refresh import refresh_dashboard
from selfos.web.rendering.navigation import life_presentation
from selfos.web.rendering.dashboard_response import dashboard_response, clear_cache
from selfos.knowledge.scoring import SCORE_DIMENSIONS

ROUTES = [('home', False), ('overall-detail', True), ('back-home', False), ('refresh-home', False)]


def baseline(source, detail):
    page = refresh_dashboard(source.decode('utf-8'))
    if detail:
        page = life_presentation(page, detail=True)
    return page.encode('utf-8')


def summarize(samples):
    return dict(median_ms=statistics.median(samples), p95_ms=sorted(samples)[-1], samples_ms=samples)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=7)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error('Use 1..100 repetitions')
    times = {mode:{name:[] for name,_ in ROUTES} for mode in ['baseline','optimized']}
    expected = {}
    with tempfile.TemporaryDirectory(prefix='selfos-render-synthetic-') as temporary:
        vault = Path(temporary) / 'vault'; vault.mkdir()
        (vault / 'PROFILE.md').write_text('- Preferred name: Synthetic visitor', encoding='utf-8')
        path = generate_dashboard(vault, {key:7 for key,_,_ in SCORE_DIMENSIONS})
        source = path.read_bytes()
        for repeat in range(args.repeats + 1):
            order = ['baseline','optimized'] if repeat % 2 == 0 else ['optimized','baseline']
            for mode in order:
                clear_cache()
                for name, detail in ROUTES:
                    start = time.perf_counter()
                    incoming = path.read_bytes()
                    response = baseline(incoming, detail) if mode == 'baseline' else dashboard_response(incoming, detail=detail)
                    elapsed = (time.perf_counter()-start)*1000
                    digest = hashlib.sha256(response).hexdigest()
                    if name in expected:
                        assert expected[name] == digest, 'Response byte parity failed'
                    else:
                        expected[name] = digest
                    if repeat:
                        times[mode][name].append(elapsed)
        report = dict(scope='Synthetic file read and in-process server markup conversion only; excludes HTTP authentication, browser resource loading and browser rendering',
            commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            source_sha256=hashlib.sha256((ROOT/'src/selfos/web/rendering/dashboard_response.py').read_bytes()).hexdigest(),
            python=platform.python_version(),platform=platform.platform(),input_bytes=len(source),
            input_sha256=hashlib.sha256(source).hexdigest(),responses=expected,repeats=args.repeats,
            order='paired alternating, one warmup sequence; optimized cache reset before each home/detail/back/refresh sequence',
            results={mode:{name:summarize(samples) for name,samples in routes.items()} for mode,routes in times.items()})
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+chr(10),encoding='utf-8')
        for name,_ in ROUTES:
            print(name, 'baseline_ms=',report['results']['baseline'][name]['median_ms'], 'optimized_ms=',report['results']['optimized'][name]['median_ms'])
    clear_cache()

if __name__ == '__main__':
    main()

"""Paired native browser navigation evidence; generated vault, no models."""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
from tests.http_helpers import serve_in_thread
from selfos.web import server as runtime
from selfos.web.rendering import dashboard_response as responses
from selfos.web.rendering.dashboard import generate_dashboard
from selfos.web.rendering.refresh import refresh_dashboard
from selfos.web.rendering.navigation import life_presentation
from selfos.knowledge.scoring import SCORE_DIMENSIONS
from selfos.security.auth import AuthManager
from selfos.sources.selection import save_sources
from selfos.sources import opencode_discovery
from selfos.web.rendering.resources import frontend_text
from benchmarks.read_index_workload import make_workload
from selfos.storage.settings import load_settings
from selfos.app import knowledge_qa as qa


def baseline(source, *, detail=False):
    page = refresh_dashboard(source.decode('utf-8'))
    return (life_presentation(page, detail=True) if detail else page).encode('utf-8')


def stop_browser(process, node, endpoint, temporary):
    try:
        close = temporary / 'close.json'
        close.write_text(json.dumps(dict(endpoint=endpoint, close=True)), encoding='utf-8')
        subprocess.run([node, str(ROOT / 'benchmarks/chat_context_browser.cjs'), str(close)], capture_output=True, timeout=10)
    except (subprocess.TimeoutExpired, OSError):
        # The optional protocol close must not bypass process reclamation.
        pass
    if os.name == 'nt':
        # Chrome can relaunch and orphan helpers after the launcher exits.
        # Terminate only processes with this unique synthetic profile path.
        profile = str(temporary / 'chrome').replace("'", "''")
        command = "Get-CimInstance Win32_Process -Filter \"Name = 'chrome.exe'\" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('" + profile + "') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        try:
            subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', command], capture_output=True, timeout=20)
        except (subprocess.TimeoutExpired, OSError):
            pass  # Continue launcher/tree reclamation even if profile lookup fails.
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name == 'nt':
            try:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=10)
            except (subprocess.TimeoutExpired, OSError):
                pass
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=7)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frontend-ref', default='perf/on-demand-dashboard', help='Use the same on-demand UI in both modes')
    parser.add_argument('--records', type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100:
        parser.error('Use 1..100 repetitions')
    if args.records < 0:
        parser.error('Records must be nonnegative')
    chrome = Path(os.environ.get('SELFOS_CHROME', 'C:/Program Files/Google/Chrome/Application/chrome.exe'))
    node = shutil.which('node')
    if not chrome.is_file() or not node:
        parser.error('Existing native Chromium and Node are required; nothing is installed automatically')
    original = responses.dashboard_response
    original_model = qa.model_state
    privacy_baseline_ref = '286e800'
    previous_privacy = subprocess.check_output(['git', 'show', privacy_baseline_ref + ':src/selfos/app/privacy.py'], cwd=ROOT).decode('utf-8')
    namespace = {'__name__': 'selfos_browser_privacy_baseline'}
    exec(compile(previous_privacy, '<trusted-git-privacy-baseline>', 'exec'), namespace)
    previous_model = namespace['model_state']
    saved = runtime.ROOT, runtime.VAULT, runtime.DASHBOARD
    discovery = opencode_discovery.discover_opencode
    samples = {'baseline': [], 'optimized': []}
    replacements = []
    if args.frontend_ref:
        def historical(name):
            raw = subprocess.check_output(['git', 'show', args.frontend_ref + ':src/selfos/resources/web/' + name], cwd=ROOT).decode('utf-8')
            return re.sub(r'@@SELFOS_RESOURCE:([^@]+)@@', lambda match: historical(match[1]), raw)
        for name in ('knowledge-quality.js', 'workload.js', 'dashboard-chat.js', 'dashboard-staging.js', 'knowledge-browser.js', 'overview.js', 'import-publication.js', 'import-controls.js'):
            resource = 'scripts/' + name
            replacements.append((frontend_text(resource).encode(), historical(resource).encode()))
        def frontend_baseline(source, *, detail=False):
            if detail:
                return life_presentation(frontend_baseline(source).decode('utf-8'), detail=True).encode('utf-8')
            page = original(source, detail=detail).replace(b'\r\n', b'\n')
            for current, previous in replacements:
                if page.count(current) != 1:
                    raise AssertionError('Expected exactly one frontend script for baseline replacement')
                page = page.replace(current, previous)
            return page
    with tempfile.TemporaryDirectory(prefix='selfos-browser-synthetic-', ignore_cleanup_errors=True) as directory:
        temporary = Path(directory)
        runtime.ROOT = temporary / 'app'; runtime.VAULT = runtime.ROOT / 'vault'
        runtime.VAULT.mkdir(parents=True)
        if args.records:
            make_workload(runtime.VAULT, args.records)
            settings = load_settings(runtime.VAULT)
            for index in range(5):
                path = runtime.VAULT / '.knowledge_rebuild' / f'{index:024x}' / '.knowledge_pipeline.json'
                path.parent.mkdir(parents=True)
                cache = {str(index * 77 + n): 'fingerprint' for n in range(77)}
                path.write_text(json.dumps(dict(policy=settings, cache=cache, summaries={key: dict(text='Generated summary ' * 250) for key in cache})), encoding='utf-8')
        class QuietHandler(runtime.Handler):
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        server.daemon_threads = False  # Join fixture handlers before restoring runtime paths.
        server.auth = AuthManager(runtime.ROOT, runtime.VAULT, directory=temporary / 'private')
        password = 'Synthetic benchmark password only'
        server.auth.reset(password); token = server.auth.login(password)
        synthetic_roots=[]
        if args.records:
            source_root=temporary / 'synthetic-conversations';source_root.mkdir()
            source_file=source_root / 'session.jsonl';source_file.write_text('',encoding='utf-8')
            canonical=runtime.VAULT / '.knowledge_pipeline.json';state=json.loads(canonical.read_text(encoding='utf-8'))
            for item in state['sources'].values():item['path']=str(source_file)
            canonical.write_text(json.dumps(state,ensure_ascii=False,sort_keys=True),encoding='utf-8')
            synthetic_roots=[str(source_root)]
        save_sources(runtime.VAULT, {'roots': synthetic_roots, 'exclusions': []})
        opencode_discovery.discover_opencode = lambda: []
        (runtime.VAULT / 'PROFILE.md').write_text('- Preferred name: Synthetic visitor', encoding='utf-8')
        runtime.DASHBOARD = generate_dashboard(runtime.VAULT, {key: 7 for key, _, _ in SCORE_DIMENSIONS})
        input_bytes = runtime.DASHBOARD.stat().st_size
        input_sha256 = hashlib.sha256(runtime.DASHBOARD.read_bytes()).hexdigest()
        origin = 'http://127.0.0.1:' + str(server.server_port)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        endpoint = 'http://127.0.0.1:' + str(port)
        output = temporary / 'sample.json'
        config = temporary / 'config.json'
        config.write_text(json.dumps(dict(endpoint=endpoint, origin=origin, token=token, output=str(output), records=args.records)), encoding='utf-8')
        process = subprocess.Popen([str(chrome), '--headless=new', '--disable-gpu', '--no-proxy-server', '--disable-features=BackForwardCache', '--no-first-run', f'--remote-debugging-port={port}', f'--user-data-dir={temporary / "chrome"}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        try:
            opener = build_opener(ProxyHandler({}))
            for _ in range(100):
                try:
                    with opener.open(endpoint + '/json/version', timeout=1) as response:
                        browser_version = json.load(response)['Browser']
                    break
                except OSError: time.sleep(.1)
            else: raise RuntimeError('Synthetic browser did not start')
            with serve_in_thread(server):
                for repeat in range(args.repeats + 1):
                    order = ('baseline', 'optimized') if repeat % 2 == 0 else ('optimized', 'baseline')
                    for mode in order:
                        responses.clear_cache()
                        responses.dashboard_response = frontend_baseline
                        qa.model_state = previous_model if mode == 'baseline' else original_model
                        result = subprocess.run([node, str(ROOT / 'benchmarks/chat_context_browser.cjs'), str(config)], capture_output=True, text=True, timeout=190)
                        if result.returncode: raise RuntimeError(result.stdout + result.stderr)
                        sample = json.loads(output.read_text())
                        if repeat: samples[mode].append(sample)
                        args.output.parent.mkdir(parents=True, exist_ok=True)
                        args.output.write_text(json.dumps(dict(incomplete=True, baseline_ref=args.frontend_ref, records=args.records, samples=samples), indent=2), encoding='utf-8')
                        print(mode, repeat, {key: round(value['ready_ms'], 2) for key, value in sample.items() if isinstance(value, dict) and 'ready_ms' in value}, flush=True)
        except Exception as error:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(dict(incomplete=True, error=str(error), baseline_ref=args.frontend_ref, records=args.records, samples=samples), indent=2), encoding='utf-8')
            raise
        finally:
            responses.dashboard_response = original
            qa.model_state = original_model
            responses.clear_cache()
            runtime.ROOT, runtime.VAULT, runtime.DASHBOARD = saved
            opencode_discovery.discover_opencode = discovery
            stop_browser(process, node, endpoint, temporary)
        results = {}
        for mode, rows in samples.items():
            results[mode] = {}
            for route in ('home', 'overall-detail', 'back-home', 'refresh-home'):
                metrics = {}
                for key in ('ready_ms', 'response_ms', 'dom_content_loaded_ms', 'load_ms', 'visible_ready_ms', 'network_idle_ms', 'fetch_count'):
                    values = [row[route][key] for row in rows]
                    metrics[key] = dict(median=statistics.median(values), p95=max(values), samples=values)
                results[mode][route] = metrics
        if not args.frontend_ref:
            for route in results['baseline']:
                assert len({row[route]['response_sha256'] for rows in samples.values() for row in rows}) == 1, 'Response parity failed'
        for route in ('home','overall-detail','back-home','refresh-home'):
            snapshots={json.dumps(row[route]['data_snapshot'],sort_keys=True) for rows in samples.values() for row in rows}
            assert len(snapshots)==1, 'Visible data parity failed: '+route
        for name in ('quality','chat','settings','staging'):
            snapshots={json.dumps(row['openings'][name]['data_snapshot'],sort_keys=True) for rows in samples.values() for row in rows}
            assert len(snapshots)==1, 'Opening data parity failed: '+name
        source_hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in ('benchmarks/chat_context_browser.py', 'benchmarks/chat_context_browser.cjs', 'src/selfos/app/privacy.py', 'src/selfos/web/rendering/dashboard_response.py', 'src/selfos/web/routes/dashboard.py')}
        report = dict(commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), source_hashes=source_hashes, python=platform.python_version(), platform=platform.platform(), browser_version=browser_version, node_version=subprocess.check_output([node, '--version'], text=True).strip(), input_bytes=input_bytes, input_sha256=input_sha256, repeats=args.repeats, samples=samples, results=results, scope='Authenticated loopback HTTP and native Chromium navigation through two animation frames after load; browser disk cache/BFCache disabled, fresh isolated browser context per sequence in one browser process, one warmup, alternating paired order. Browser/process/auth setup excluded. Source roots empty and native discovery stubbed. No paid models or personal data.')
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report['frontend_ref'] = args.frontend_ref
        report['privacy_baseline_ref'] = privacy_baseline_ref
        report['privacy_baseline_sha256'] = hashlib.sha256(previous_privacy.encode()).hexdigest()
        report['scope'] += ' Both modes use identical on-demand frontend scripts from the recorded frontend revision; only qa.model_state switches between baseline privacy code and current implementation. This isolates privacy evaluation work, not the entire lazy-loading PR.'
        report['incomplete'] = False
        report['records'] = args.records
        report['saved_parts'] = 385 if args.records else 0
        report['scope'] += ' Visible readiness and fetch completion are separately recorded; explicit first-opening timings included in each sample. Frontend-revision mode uses identical current backend and synthetic vault, replacing exactly one copy of each selected script. Populated fixtures permit only their temporary synthetic source directory, so QA context can expose generated projects.'
        report['opening_results'] = {mode: {name: {metric: dict(median=statistics.median(values), p95=max(values), samples=values)
            for metric in ('ready_ms', 'fetch_count') for values in [[row['openings'][name][metric] for row in rows]]}
            for name in ('quality', 'chat', 'settings', 'staging')} for mode, rows in samples.items()}
        report['source_hashes'].update({str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / 'src/selfos/resources/web/scripts').glob('*.js')})
        report['scope'] += ' Tail statistic uses the largest observed sample, not a precise population p95. Application caches stay warm across alternating modes; this is not a cold-disk comparison.'
        report['scope']=report['scope'].replace('Source roots empty and native discovery stubbed.', 'Native discovery is stubbed; source selection permits only generated temporary sources for populated fixtures and is empty otherwise.')
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

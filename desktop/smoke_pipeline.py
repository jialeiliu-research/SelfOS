"""Exercise the frozen worker subprocess using invented sources and a fake model."""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    help_result = subprocess.run([str(args.binary.resolve()), '-u', '-m', 'selfos', 'knowledge', '--help'], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    assert help_result.returncode == 0 and '--onboarding-preview' in help_result.stdout, help_result.stderr
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests/browser'))
    from integration_fixture import ModelFixture, create_profile
    with tempfile.TemporaryDirectory(prefix='selfos-frozen-pipeline-') as directory, ModelFixture() as model:
        root = Path(directory)
        profile = create_profile(root)
        (root / 'vault/.knowledge_pipeline.json').unlink()
        # This fixed value is accepted only by the local ModelFixture above.
        (root / '.selfos-model.json').write_text(json.dumps({'provider': 'openai', 'model': 'fixture-model', 'base_url': model.base_url, 'api_key': 'synthetic-fixture-key', 'proxy_mode': 'direct'}), encoding='utf-8')
        env = dict(os.environ, LOCALAPPDATA=str(root / 'private'), HOME=str(root / 'private'))
        process = subprocess.Popen([str(args.binary.resolve()), '--root', str(root), '--port', '0', '--no-browser'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        def expire():
            # EOF requests service shutdown even if an SSE peer stays open.
            try: process.stdin.close()
            except OSError: pass
        watchdog = threading.Timer(150, expire)
        watchdog.daemon = True
        watchdog.start()
        ready = queue.Queue()
        def read():
            for line in process.stdout:
                if line.startswith('SelfOS running at '): ready.put(line.strip().removeprefix('SelfOS running at '))
        threading.Thread(target=read, daemon=True).start()
        try:
            base = ready.get(timeout=60)
            opener = build_opener(ProxyHandler({}))
            cookie = ''
            def request(path, body=None):
                data = json.dumps(body).encode() if body is not None else None
                try: response = opener.open(Request(base + path, data=data, headers={'Cookie': cookie}), timeout=120)
                except HTTPError as error: response = error
                with response:
                    if response.headers.get('Content-Type', '').startswith('text/event-stream'):
                        deadline = time.monotonic() + 90
                        chunks = []
                        while time.monotonic() < deadline:
                            line = response.readline()
                            if not line: break
                            chunks.append(line)
                            if line.startswith(b'data: ') and json.loads(line[6:]).get('done'): break
                        else:
                            events = [chunk for chunk in chunks if chunk.startswith(b'data: ')]
                            _, run, _ = request('/__knowledge_run__')
                            raise TimeoutError('Synthetic import exceeded its absolute deadline; model requests=' + str(len(model.requests)) + '; run=' + run.decode('utf-8', errors='replace') + '; events=' + b''.join(events[-8:]).decode('utf-8', errors='replace'))
                        return response.code, b''.join(chunks), response.headers
                    return response.code, response.read(), response.headers
            assert request('/__knowledge__')[0] == 401
            code, body, headers = request('/auth/setup', {'password': '<synthetic desktop password>'})
            assert code == 200, body
            cookie = headers['Set-Cookie'].split(';')[0]
            assert request('/')[0] == 200
            assert request('/__onboarding__', {'action': 'save_sources', 'sources': {'roots': [str(profile['source_root'])], 'exclusions': []}})[0] == 200
            code, body, _ = request('/__onboarding__', {'action': 'preview'})
            assert code == 200, body
            preview = json.loads(body)['preview']['id']
            assert not model.requests
            assert request('/__model_test__', {})[0] == 200
            code, body, _ = request('/__onboarding__', {'action': 'start', 'preview_id': preview})
            assert code == 200, body
            assert request(json.loads(body)['stream_url'])[0] == 200
            state = json.loads((root / 'vault/.knowledge_pipeline.json').read_text(encoding='utf-8'))
            assert len(state['cards']) == 2 and model.extractions == 2
            assert all(card['intent'] == 'Build reliable checkpointed knowledge import' for card in state['cards'].values())
            assert all(path.read_bytes() == original for path, original in profile['original_bytes'].items())
            assert request('/auth/logout', {})[0] == 200
            assert request('/__knowledge__')[0] == 401
            process.stdin.write('shutdown\n')
            process.stdin.flush()
            code = process.wait(timeout=20)
            assert code == 0, f'Backend exit {code}: {process.stderr.read()}'
            print('Frozen worker: authenticated SSE import, two extracted projects, original preservation, logout and cooperative shutdown passed (fake provider only).')
        finally:
            watchdog.cancel()
            if process.poll() is None:
                try:
                    process.stdin.write('shutdown\n')
                    process.stdin.flush()
                    process.wait(timeout=20)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(timeout=10)

if __name__ == '__main__':
    main()

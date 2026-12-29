"""Check the actual packaged service with an empty, isolated data root."""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
from urllib.request import urlopen

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='selfos-desktop-smoke-') as directory:
        env = dict(os.environ, LOCALAPPDATA=directory, HOME=directory)
        process = subprocess.Popen([str(args.binary.resolve()), '--root', str(Path(directory) / 'data'), '--port', '0', '--no-browser'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        lines = queue.Queue()
        def read():
            for line in process.stdout:
                if line.startswith('SelfOS running at '):
                    lines.put(line.strip().removeprefix('SelfOS running at '))
        threading.Thread(target=read, daemon=True).start()
        try:
            url = lines.get(timeout=60)
            with urlopen(url + '/auth/status', timeout=10) as response:
                assert json.load(response) == {'state': 'setup', 'authenticated': False}
            process.stdin.write('shutdown\n')
            process.stdin.flush()
            code = process.wait(timeout=20)
            assert code == 0, f'Backend exit {code}: {process.stderr.read()}'
            print('Packaged backend: startup, isolated first-run authentication, parent-owned shutdown passed.')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)

if __name__ == '__main__':
    main()

"""Build the Python sidecar for the current native release target."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig

TARGETS = {'x86_64-pc-windows-msvc': 'win32', 'aarch64-apple-darwin': 'darwin'}
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', required=True, choices=TARGETS)
    args = parser.parse_args()
    if sys.platform != TARGETS[args.target]:
        parser.error('Build the sidecar on its native OS runner.')
    import platform
    machine = platform.machine().lower()
    if args.target.startswith('aarch64') and machine not in ('arm64', 'aarch64'):
        parser.error('macOS release requires an Apple Silicon runner.')
    if args.target.startswith('x86_64') and sysconfig.get_platform() != 'win-amd64':
        parser.error('Windows release requires an x64 runner.')
    root = Path(__file__).resolve().parent
    dist = root / 'backend-dist'
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--name', 'selfos-backend', '--collect-all', 'selfos', '--distpath', str(dist), '--workpath', str(root / 'backend-build'), '--specpath', str(root / 'backend-build'), str(root / 'backend_entry.py')], check=True)
    suffix = '.exe' if sys.platform == 'win32' else ''
    destination = root / 'src-tauri/binaries' / f'selfos-backend-{args.target}{suffix}'
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dist / ('selfos-backend' + suffix), destination)
    print(destination)

if __name__ == '__main__':
    main()

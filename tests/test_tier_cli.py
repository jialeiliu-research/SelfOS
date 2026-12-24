from pathlib import Path
import json
import subprocess
import sys


def test_root_invocation_exposes_explicit_tier_options(tmp_path):
    inventory = tmp_path / 'empty-inventory.json'
    result = subprocess.run([sys.executable, '-m', 'pytest', '--full', '--collect-only', '-q',
        '-o', 'python_files=', '--tier-inventory', str(inventory)],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=60)
    assert result.returncode == 5, result.stdout + result.stderr
    assert json.loads(inventory.read_text(encoding='utf-8')) == {'cases': {}}

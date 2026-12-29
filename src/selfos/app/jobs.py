"""Ephemeral knowledge job state and nonblocking subprocess output."""
import queue
import re
import threading
import os
import sys
import subprocess
import tempfile
import uuid
from pathlib import Path

def reserve_job(run_state, lock, *, origin):
    """Claim startup as well as running work under one shared application lock."""
    if origin not in ('manual', 'schedule'):
        raise ValueError('Unsupported knowledge job origin')
    with lock:
        if run_state.get('stop_file') is not None:
            return None
        owner = dict(stop_file=Path(tempfile.gettempdir()) / ('selfos-stop-' + uuid.uuid4().hex),
                     job_id=uuid.uuid4().hex)
        run_state.clear()
        run_state.update(**owner, origin=origin, process=None, phase='starting',
                         saved=set(), total=0, last_line='', result=None)
        return owner


def attach_job(run_state, lock, identity, process):
    with lock:
        if run_state.get('job_id') != identity or run_state.get('stop_file') is None:
            return False
        run_state['process'] = process
        return True


def finish_job(run_state, lock, identity, outcome):
    """Only the reserved owner may release a job, after its process has exited."""
    with lock:
        process = run_state.get('process')
        if (run_state.get('job_id') != identity or run_state.get('stop_file') is None
                or (process is not None and process.poll() is None)):
            return False
        run_state.update(stop_file=None, process=None, result=dict(outcome),
                         phase='stopped' if outcome['cancelled'] else 'completed' if outcome['ok'] else 'failed')
        return True

def command(name, root, *options):
    if name not in ('knowledge', 'harvest'):
        raise ValueError('Unsupported background command')
    return [sys.executable, '-u', '-m', 'selfos', name, '--root', str(Path(root).resolve()), *options]

def child_environment():
    import selfos
    environment = os.environ.copy()
    # Checkout execution needs src on the child's search path. This also works
    # for installed packages; the data directory never determines import paths.
    package_parent = str(Path(selfos.__file__).resolve().parent.parent)
    current = environment.get('PYTHONPATH', '')
    environment['PYTHONPATH'] = package_parent + (os.pathsep + current if current else '')
    environment['PYTHONIOENCODING'] = 'utf-8'
    if getattr(sys, 'frozen', False):
        environment['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    return environment


def worker_options():
    # Background workers must not inherit the desktop parent's control pipe.
    options = {'stdin': subprocess.DEVNULL}
    if os.name == 'nt' and getattr(sys, 'frozen', False):
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
    return options

def knowledge_run_status(run_state, lock):
    """Return only public, ephemeral task metadata; never expose process or paths."""
    with lock:
        run = run_state
        marker = run.get('stop_file')
        proc = run.get('process')
        running = marker is not None
        phase = run.get('phase', 'idle')
        if running:
            phase = ('stopping' if marker.exists() else
                     'starting' if proc is None else
                     'finishing' if proc.poll() is not None else 'running')
        return dict(running=running, phase=phase, job_id=run.get('job_id'),
                    completed=len(run.get('saved', set())), total=run.get('total', 0),
                    last_line=run.get('last_line', ''), result=run.get('result'))

def knowledge_run_line(line, run_state, lock):
    with lock:
        run_state['last_line'] = line[:2000]
        total = re.search(r'Knowledge: \d+ compact session parts, (\d+) pending', line)
        if total: run_state['total'] = int(total.group(1))
        saved = re.search(r'Saved (?:session|batch) (\d+)/(\d+)', line)
        if saved:
            run_state.setdefault('saved', set()).add(int(saved.group(1)))
            run_state['total'] = int(saved.group(2))

def process_lines(proc, on_line=None, heartbeat=10):
    """Drain stdout independently so a quiet child never blocks SSE heartbeats."""
    output=queue.Queue()
    def read():
        try:
            while True:
                line=proc.stdout.readline()
                if line=='':break
                if on_line is not None: on_line(line.rstrip('\n'))
                output.put(('line',line))
            output.put(('done',None))
        except Exception as error:output.put(('error',error))
    reader = threading.Thread(target=read,daemon=True)
    proc._selfos_output_reader = reader
    reader.start()
    while True:
        try:kind,value=output.get(timeout=heartbeat)
        except queue.Empty:
            yield None
            continue
        if kind=='error':raise value
        if kind=='done':
            if proc.poll() is None:proc.wait()
            return
        yield value

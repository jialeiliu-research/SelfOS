"""Packaged service with parent-owned lifetime; no user commands are accepted."""
import signal
import sys
import threading
import _thread

def main():
    if sys.stdout is not None:
        sys.stdout.reconfigure(line_buffering=True)
    # Existing AI workers use [sys.executable, '-u', '-m', 'selfos', ...].
    # In a frozen build sys.executable points back to this sidecar.
    arguments = sys.argv[1:]
    if arguments[:1] == ['-u']:
        arguments = arguments[1:]
    if arguments[:2] == ['-m', 'selfos']:
        sys.argv = [sys.argv[0], *arguments[2:]]
        from selfos.app.cli import main as cli
        cli()
        return
    def parent_lifetime():
        # A close command or a crashed parent's closed pipe stops this process.
        sys.stdin.readline()
        _thread.interrupt_main()
    # Install the handler before the reader can observe EOF.
    def shutdown(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, shutdown)
    threading.Thread(target=parent_lifetime, daemon=True).start()
    # The CLI selects SELFOS_ROOT before importing root-dependent modules.
    from selfos.app.cli import serve
    try:
        serve()
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()

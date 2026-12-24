"""Function-scoped lifecycle for synthetic loopback HTTP servers."""
from contextlib import contextmanager
import threading


@contextmanager
def serve_in_thread(server, *, release=None):
    """Serve an already-configured server; release blocked handlers before closing."""
    thread = threading.Thread(
        target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
    try:
        thread.start()
    except BaseException:
        server.server_close()
        raise
    try:
        yield thread
    finally:
        try:
            if release is not None:
                release()
        finally:
            try:
                server.shutdown()
            finally:
                try:
                    server.server_close()
                finally:
                    thread.join(timeout=5)
                    if thread.is_alive():
                        raise AssertionError('Synthetic HTTP serving thread did not stop')

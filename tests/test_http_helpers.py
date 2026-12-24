"""Lifecycle contracts for isolated synthetic HTTP fixtures."""
import socket
import threading
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen

import pytest


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b'synthetic response'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.mark.parametrize('body_fails', [False, True])
def test_listener_and_thread_close_after_fixture_body(body_fails):
    from tests.http_helpers import serve_in_thread
    server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
    class BodyFailure(Exception):
        pass
    expectation = pytest.raises(BodyFailure, match='fixture body failed') if body_fails else nullcontext()
    with expectation:
        with serve_in_thread(server) as thread:
            with urlopen(f'http://127.0.0.1:{server.server_port}/', timeout=2) as response:
                assert response.read() == b'synthetic response'
            if body_fails:
                raise BodyFailure('fixture body failed')
    assert server.socket.fileno() == -1
    assert not thread.is_alive()


def test_blocked_request_is_released_before_shutdown_joins_workers():
    from tests.http_helpers import serve_in_thread
    entered, release, completed = threading.Event(), threading.Event(), threading.Event()
    class BlockedHandler(QuietHandler):
        def do_GET(self):
            entered.set()
            if release.wait(2):
                super().do_GET()
                completed.set()
    server = ThreadingHTTPServer(('127.0.0.1', 0), BlockedHandler)
    with socket.create_connection(server.server_address, timeout=2) as client:
        with serve_in_thread(server, release=release.set) as thread:
            client.sendall(b'GET / HTTP/1.0\r\nHost: localhost\r\n\r\n')
            assert entered.wait(2), 'synthetic handler did not receive request'
        assert b'synthetic response' in b''.join(iter(lambda: client.recv(4096), b''))
    assert completed.is_set()
    assert not thread.is_alive()
    assert server.socket.fileno() == -1


def test_release_failure_still_closes_listener_and_thread():
    from tests.http_helpers import serve_in_thread
    server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
    def fail_release():
        raise ValueError('synthetic release failure')
    with pytest.raises(ValueError, match='synthetic release failure'):
        with serve_in_thread(server, release=fail_release) as thread:
            with urlopen(f'http://127.0.0.1:{server.server_port}/', timeout=2) as response:
                assert response.read() == b'synthetic response'
    assert server.socket.fileno() == -1
    assert not thread.is_alive()

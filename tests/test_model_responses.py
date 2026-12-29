import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request

import pytest
from selfos.providers.client import adapt_request, normalize_response, request_opener
from selfos.providers.responses import adapt_body, uses_responses
from selfos.providers.settings import save_config, load_config
from selfos.storage.usage import RequestUsage


def body():
    return {'model': 'unused', 'max_tokens': 128, 'system': 'Use synthetic test data only.',
            'messages': [{'role': 'user', 'content': 'Return ok=true.'}],
            'tools': [{'name': 'connection_check', 'input_schema': {'type': 'object'}}],
            'tool_choice': {'name': 'connection_check'}}


def test_gpt6_uses_responses_without_disabling_reasoning(tmp_path):
    save_config(tmp_path, {'provider': 'openai', 'model': 'gpt-6.1-sol',
                          'base_url': 'http://localhost:6655/openai/v1', 'api_key': 'fixture'})
    request = adapt_request(Request('http://unused', data=json.dumps(body()).encode()), load_config(tmp_path))
    sent = json.loads(request.data)
    assert request.full_url == 'http://localhost:6655/openai/v1/responses'
    assert sent['model'] == 'gpt-6.1-sol' and sent['max_output_tokens'] == 128
    assert 'max_tokens' not in sent and 'reasoning_effort' not in sent
    assert sent['instructions'] == body()['system']
    assert sent['tool_choice'] == {'type': 'function', 'name': 'connection_check'}
    assert sent['tools'][0]['parameters'] == {'type': 'object'}
    assert request.get_header('Authorization') == 'Bearer fixture'


@pytest.mark.parametrize('provider,model', [('anthropic', 'gpt-6.1-sol'), ('openai', 'gpt-4.1-mini'),
                                         ('openai', 'deepseek-chat'), ('openai', 'local-model')])
def test_other_interfaces_keep_existing_protocol(provider, model):
    assert not uses_responses({'provider': provider, 'model': model})


def test_tool_result_round_trip_preserves_call_identity():
    request = body()
    request['messages'] += [{'role': 'assistant', 'content': [{'type': 'tool_use', 'id': 'call_1',
                                'name': 'lookup', 'input': {'query': 'synthetic'}}]},
                            {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'call_1',
                                'content': [{'type': 'text', 'text': 'found'}]}]}]
    sent = adapt_body(request)
    assert sent['input'][1] == {'type': 'function_call', 'call_id': 'call_1', 'name': 'lookup',
                                'arguments': json.dumps({'query': 'synthetic'})}
    assert sent['input'][2] == {'type': 'function_call_output', 'call_id': 'call_1', 'output': 'found'}
    result = normalize_response({'status': 'completed', 'output': [{'type': 'function_call', 'call_id': 'call_1',
                                 'name': 'lookup', 'arguments': '{"ok":true}'}]}, 'openai')
    assert result['content'] == [{'type': 'tool_use', 'id': 'call_1', 'name': 'lookup', 'input': {'ok': True}}]


def test_responses_text_and_truncation_are_normalized():
    result = normalize_response({'status': 'incomplete', 'output': [{'type': 'reasoning'},
                        {'type': 'message', 'content': [{'type': 'output_text', 'text': 'partial'}]}]}, 'openai')
    assert result == {'content': [{'type': 'text', 'text': 'partial'}], 'stop_reason': 'max_tokens'}
    with pytest.raises(RuntimeError, match='failed'):
        normalize_response({'status': 'failed', 'output': [], 'error': {'code': 'fixture'}}, 'openai')


def test_unsupported_content_is_not_silently_lost():
    request = body(); request['messages'][0]['content'] = [{'type': 'unknown'}]
    with pytest.raises(ValueError, match='Unsupported'):
        adapt_body(request)


@pytest.mark.parametrize('data', [[], None, 42])
def test_invalid_legacy_envelopes_keep_repairable_error_type(data):
    with pytest.raises(TypeError):
        normalize_response(data, 'openai')


@pytest.mark.integration
def test_actual_responses_http_records_usage_and_bypasses_proxy_for_loopback(tmp_path):
    captured = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            sent = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            captured.append((self.path, sent))
            result = {'object': 'response', 'status': 'completed',
                      'output': [{'type': 'function_call', 'call_id': 'call_test', 'name': 'connection_check', 'arguments': '{"ok":true}'}],
                      'usage': {'input_tokens': 20, 'output_tokens': 5, 'input_tokens_details': {'cached_tokens': 3}}}
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
            self.wfile.write(json.dumps(result).encode())
        def log_message(self, *args): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        save_config(tmp_path, {'provider': 'openai', 'model': 'gpt-6.1-sol',
                    'base_url': f'http://127.0.0.1:{server.server_port}/v1',
                    'proxy_mode': 'manual', 'proxy_url': 'http://127.0.0.1:1'})
        usage = RequestUsage(tmp_path / 'vault', 'a' * 32, 2)
        with request_opener(tmp_path, budget=usage)(Request('http://unused', data=json.dumps(body()).encode())) as response:
            result = json.loads(response.read())
        assert result['content'][0]['input'] == {'ok': True}
        assert captured[0][0] == '/v1/responses'
        report = usage.status()
        assert report['used'] == 1 and report['input_tokens'] == 20 and report['output_tokens'] == 5
        assert report['cache_read_tokens'] == 3 and report['missing_usage'] == 0
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)

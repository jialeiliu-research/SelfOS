"""Responses transport for GPT-6 models; other OpenAI-compatible models keep Chat Completions."""
import json


def uses_responses(config):
    return config['provider'] == 'openai' and config['model'].startswith('gpt-6')


def text_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(x, dict) and x.get('type') == 'text' for x in value):
        return '\n'.join(x['text'] for x in value)
    raise ValueError('Unsupported Responses text content')


def adapt_body(body):
    inputs = []
    for message in body['messages']:
        content = message['content']
        if isinstance(content, str):
            inputs.append({'role': message['role'], 'content': content})
            continue
        for block in content:
            if block['type'] == 'text':
                inputs.append({'role': message['role'], 'content': block['text']})
            elif block['type'] == 'tool_use':
                inputs.append({'type': 'function_call', 'call_id': block['id'],
                               'name': block['name'], 'arguments': json.dumps(block['input'])})
            elif block['type'] == 'tool_result':
                inputs.append({'type': 'function_call_output', 'call_id': block['tool_use_id'],
                               'output': text_content(block['content'])})
            else:
                raise ValueError('Unsupported Responses message content')
    result = {'model': body['model'], 'max_output_tokens': body['max_tokens'], 'input': inputs}
    if body.get('system'):
        result['instructions'] = text_content(body['system'])
    if body.get('tools'):
        result['tools'] = [{'type': 'function', 'name': tool['name'], 'description': tool.get('description', ''),
                            'parameters': tool['input_schema'], 'strict': False} for tool in body['tools']]
        choice = body.get('tool_choice', {})
        if choice.get('name'):
            result['tool_choice'] = {'type': 'function', 'name': choice['name']}
            result['parallel_tool_calls'] = False
        elif choice.get('type') == 'any':
            result['tool_choice'] = 'required'
    return result


def normalize(data):
    if data.get('status') == 'failed' or data.get('error'):
        raise RuntimeError('Model Responses request failed')
    content = []
    for item in data['output']:
        if item.get('type') == 'message':
            for block in item.get('content', []):
                if block.get('type') == 'output_text':
                    content.append({'type': 'text', 'text': block['text']})
        elif item.get('type') == 'function_call':
            content.append({'type': 'tool_use', 'id': item['call_id'],
                            'name': item['name'], 'input': json.loads(item['arguments'])})
    return {'content': content, 'stop_reason': 'max_tokens' if data.get('status') == 'incomplete' else 'end_turn'}


def usage_for_observer(data):
    """Keep raw Responses usage and expose its equivalent OpenAI accounting fields."""
    usage = data.get('usage')
    if not isinstance(usage, dict):
        return data
    mapped = dict(usage)
    if 'input_tokens' in usage:
        mapped['prompt_tokens'] = usage['input_tokens']
    if 'output_tokens' in usage:
        mapped['completion_tokens'] = usage['output_tokens']
    details = usage.get('input_tokens_details')
    if isinstance(details, dict):
        mapped['prompt_tokens_details'] = dict(details)
    return {**data, 'usage': mapped}

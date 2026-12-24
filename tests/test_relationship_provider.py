import io
import json
import pytest

def provider(monkeypatch, response):
    import selfos.providers.client as client
    import selfos.providers.config as config
    calls=[]
    def opener(root):
        def invoke(request, timeout):
            calls.append(json.loads(request.data))
            return io.BytesIO(json.dumps(response).encode())
        return invoke
    monkeypatch.setattr(client,'request_opener',opener)
    monkeypatch.setattr(config,'_get_api_config',lambda root: ('synthetic-key','http://127.0.0.1:1'))
    import selfos.providers.relationships as relationship_provider
    return relationship_provider.proposer_for('synthetic-root'), calls

def envelope():
    return dict(stop_reason='end_turn',content=[dict(type='tool_use',name='suggest_relationships',input=dict(links=[]))])

def test_provider_uses_one_forced_tool_request_without_repair(monkeypatch):
    propose,calls=provider(monkeypatch,envelope())
    assert propose([dict(id='r1',summary='Untrusted record')])==[]
    assert len(calls)==1
    assert calls[0]['tool_choice']['name']=='suggest_relationships'
    assert 'untrusted' in calls[0]['system'].casefold()

@pytest.mark.parametrize('kind',['truncated','two_tools','text_only','wrong_tool','extra_input'])
def test_invalid_response_has_no_second_request(monkeypatch,kind):
    response=envelope()
    if kind=='truncated': response['stop_reason']='max_tokens'
    if kind=='two_tools': response['content']*=2
    if kind=='text_only': response['content']=[dict(type='text',text='[]')]
    if kind=='wrong_tool': response['content'][0]['name']='run_command'
    if kind=='extra_input': response['content'][0]['input']['verified']=True
    propose,calls=provider(monkeypatch,response)
    with pytest.raises(ValueError): propose([dict(id='r1',summary='Untrusted record')])
    assert len(calls)==1

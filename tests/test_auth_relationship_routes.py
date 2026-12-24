import pytest
from tests.test_auth_http import http
from tests.test_relationship_service import prepare,add_request


def setup(http,tmp_path):
    request,auth=http
    auth.setup('synthetic relationship password')
    cookie='selfos_session='+auth.login('synthetic relationship password')
    vault=tmp_path/'app/vault';vault.mkdir(parents=True,exist_ok=True)
    _,ids=prepare(vault)
    return request,cookie,vault,ids


def test_relationship_api_requires_login_and_publishes_user_link(http,tmp_path):
    request,_=http
    assert request('/__knowledge_relationships__?record=unknown')[0]==401
    assert request('/__knowledge_relationships__',{})[0]==401
    request,cookie,_,ids=setup(http,tmp_path)
    code,view,_=request('/__knowledge_relationships__?record='+ids[0],cookie=cookie)
    assert code==200
    code,result,_=request('/__knowledge_relationships__',add_request(view,ids),cookie)
    assert code==200 and result['action_id']
    code,view,_=request('/__knowledge_relationships__?record='+ids[0],cookie=cookie)
    assert code==200 and view['items'][0]['target']['id']==ids[1]


def test_relationship_routes_reject_cross_origin_and_active_import(http,tmp_path,monkeypatch):
    import selfos.web.server as server
    request,cookie,vault,ids=setup(http,tmp_path)
    url='/__knowledge_relationships__?record='+ids[0]
    assert request(url,cookie=cookie,headers={'Origin':'http://attacker.test'})[0]==403
    assert request('/__knowledge_relationships__',{},cookie,headers={'Origin':'http://attacker.test'})[0]==403
    monkeypatch.setitem(server.KNOWLEDGE_RUN,'stop_file',tmp_path/'synthetic-stop')
    assert request('/__knowledge_relationships__',{},cookie)[0]==409
    assert not (vault/'.knowledge_relationships.json').exists()


@pytest.mark.parametrize('query',['record=bad','record=bad&unexpected=x','record=bad&record=other','record=bad&limit=true'])
def test_relationship_query_fields_are_strict(http,tmp_path,query):
    request,cookie,_,_=setup(http,tmp_path)
    assert request('/__knowledge_relationships__?'+query,cookie=cookie)[0]==400


def test_relationship_post_cannot_assert_model_origin_or_chunked_framing(http,tmp_path):
    request,cookie,vault,ids=setup(http,tmp_path)
    _,view,_=request('/__knowledge_relationships__?record='+ids[0],cookie=cookie)
    payload={**add_request(view,ids),'origin':'model'}
    assert request('/__knowledge_relationships__',payload,cookie)[0]==400
    assert request('/__knowledge_relationships__',{},cookie,headers={'Transfer-Encoding':'chunked'})[0]==400
    assert not (vault/'.knowledge_relationships.json').exists()


def test_private_connection_export_has_an_actionable_error_code(http,tmp_path):
    import json
    from selfos.app.relationships import related_records,change_relationship
    request,cookie,vault,ids=setup(http,tmp_path)
    view=related_records(vault,ids[0])
    change_relationship(vault,add_request(view,ids))
    (vault/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[str(vault/'.knowledge_uploads/originals/source-2')])))
    code,result,_=request('/__privacy__',dict(action='export',backups=True),cookie)
    assert code==400 and result['code']=='privacy_relationship_history'

def test_candidate_route_and_explicit_suggestion_dispatch(http,tmp_path,monkeypatch):
    import selfos.app.relationships as service
    request,cookie,vault,ids=setup(http,tmp_path)
    code,candidates,_=request('/__knowledge_relationships__?mode=candidates&record='+ids[0],cookie=cookie)
    assert code==200 and [row['id'] for row in candidates['items']]==[ids[1]]
    calls=[]
    def suggest(*args,**kwargs):calls.append((args,kwargs));return dict(ok=True)
    monkeypatch.setattr(service,'suggest_relationships',suggest)
    payload=dict(operation='suggest',record=ids[0],revision=candidates['revision'],request_id='synthetic-route-suggestion')
    assert request('/__knowledge_relationships__',payload,cookie)[0]==200 and len(calls)==1
    assert request('/__knowledge_relationships__',{**payload,'extra':True},cookie)[0]==400 and len(calls)==1

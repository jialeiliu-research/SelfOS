from types import SimpleNamespace
from selfos.web.routes.dashboard import DashboardRoutes


class Handler(DashboardRoutes):
    path='/__life_overview__'
    def __init__(self, vault, authenticated=True):
        self.runtime=SimpleNamespace(VAULT=vault)
        self.authenticated=authenticated
        self.result=None
    def _local_request(self):return True
    def _auth_guard(self):
        if not self.authenticated:self._send_json(401,{'code':'login_required'})
        return self.authenticated
    def _send_json(self, code, body):self.result=(code,body)


def test_life_requires_auth_and_missing_scores_stay_unknown(tmp_path):
    h=Handler(tmp_path,False);h.do_GET();assert h.result[0]==401
    h=Handler(tmp_path);h.do_GET();assert h.result[0]==200
    assert len(h.result[1]['dimensions'])==7
    assert all(x['score'] is None for x in h.result[1]['dimensions'])
    assert h.result[1]['history']==[]


def test_life_uses_existing_scores_and_preserves_source(tmp_path):
    source=tmp_path/'SCORES.md';raw=b'- 2026-01-01 | career: 7 | health: null\n- 2026-01-02 | career: 8 | family: skip\n'
    source.write_bytes(raw)
    h=Handler(tmp_path);h.do_GET();data=h.result[1]
    assert next(x for x in data['dimensions'] if x['key']=='career')['score']==8
    assert next(x for x in data['dimensions'] if x['key']=='health')['score'] is None
    assert all(x['key']!='family' for x in data['dimensions'])
    assert source.read_bytes()==raw


def test_life_rejects_oversized_metadata(tmp_path):
    (tmp_path/'SCORES.md').write_bytes(b'x'*(4*1024*1024+1))
    h=Handler(tmp_path);h.do_GET();assert h.result==(400,{'code':'scores_unavailable'})

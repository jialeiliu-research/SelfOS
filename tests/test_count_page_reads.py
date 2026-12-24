import json
from pathlib import Path

from selfos.app import knowledge_status, library
from selfos.storage.settings import load_settings
from selfos.web.rendering.product_layout import simplify_dashboard


def test_count_only_reuses_unchanged_checkpoint_and_refreshes(tmp_path, monkeypatch):
    settings = load_settings(tmp_path)
    path = tmp_path / '.knowledge_rebuild' / 'a' / '.knowledge_pipeline.json'
    path.parent.mkdir(parents=True)
    state = dict(policy=settings, cache={'s': 'fingerprint'}, summaries={'s': {'text': 'x' * 10000}})
    path.write_text(json.dumps(state))
    assert knowledge_status.saved_summary_count(tmp_path, settings) == 1
    original = Path.read_text
    reads = []
    def read(self, *args, **kwargs):
        if self == path:
            reads.append(self)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', read)
    assert knowledge_status.saved_summary_count(tmp_path, settings) == 1
    assert reads == []
    state['cache']['t'] = 'next'
    state['summaries']['t'] = {}
    path.write_text(json.dumps(state))
    assert knowledge_status.saved_summary_count(tmp_path, settings) == 2
    assert reads == [path]
    path.unlink()
    assert knowledge_status.saved_summary_count(tmp_path, settings) == 0


def test_page_formats_only_requested_records(tmp_path, monkeypatch):
    from benchmarks.read_index_workload import make_workload
    make_workload(tmp_path, 100)
    library._view(tmp_path)
    calls = []
    original = library.match_fields
    def match(*args):
        calls.append(True)
        return original(*args)
    monkeypatch.setattr(library, 'match_fields', match)
    page = library.list_knowledge(tmp_path, offset=20, limit=20)
    assert len(page['items']) == 20
    assert page['total'] > 40
    assert len(calls) == 20
    all_rows = library.list_knowledge(tmp_path, limit=200)
    assert page['items'] == all_rows['items'][20:40]


def test_status_does_not_load_full_saved_summaries(tmp_path, monkeypatch):
    def forbidden(*args):
        raise AssertionError('status must not materialize saved summaries')
    monkeypatch.setattr(knowledge_status, '_saved_summaries', forbidden)
    assert knowledge_status.get_status(tmp_path)['saved_checkpoints'] == 0


def test_count_matches_import_loader_with_duplicate_and_invalid_snapshots(tmp_path):
    settings = load_settings(tmp_path)
    for name, cache, summaries in [('a', {'s': 'same'}, {'s': {}}),
                                    ('b', {'s': 'same', 't': 'new'}, {'s': {}, 't': {}}),
                                    ('c', {'missing': 'x'}, {})]:
        path = tmp_path / '.knowledge_rebuild' / name / '.knowledge_pipeline.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(policy=settings, cache=cache, summaries=summaries)))
    path = tmp_path / '.knowledge_rebuild' / 'broken' / '.knowledge_pipeline.json'
    path.parent.mkdir(parents=True)
    path.write_text('invalid JSON')
    assert knowledge_status.saved_summary_count(tmp_path, settings) == len(
        knowledge_status._saved_summaries(tmp_path, settings, lambda: False)) == 2


def test_malformed_fingerprint_keeps_prior_valid_count(tmp_path):
    settings = load_settings(tmp_path)
    path = tmp_path / '.knowledge_rebuild' / 'broken' / '.knowledge_pipeline.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(policy=settings, cache={'valid': 'fp', 'broken': []},
                                    summaries={'valid': {}, 'broken': {}})))
    assert knowledge_status.saved_summary_count(tmp_path, settings) == len(
        knowledge_status._saved_summaries(tmp_path, settings, lambda: False)) == 1


def test_owned_chinese_footer_removed_but_custom_content_preserved():
    footer = '<footer>SelfOS · 数据来源: vault/ · <a href="vault/90_Inbox/">查看原始摘要</a></footer>'
    page = '<html><head></head><body>' + footer + '</body></html>'
    assert footer not in simplify_dashboard(page)
    custom = page.replace('查看原始摘要', 'My custom notes')
    assert 'My custom notes' in simplify_dashboard(custom)

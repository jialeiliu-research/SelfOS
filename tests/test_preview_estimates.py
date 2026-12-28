"""Preview workload reads bounded metadata, not conversation originals."""
import hashlib
import json
from pathlib import Path

import pytest

from selfos.app.onboarding import build_preview, resolve_preview
from selfos.knowledge.identity import digest
from selfos.knowledge.settings import policy_hash
from selfos.sources.selection import save_sources
from selfos.storage.settings import load_settings, save_settings
from tests.test_knowledge_service import source, summarize, refine


@pytest.fixture
def preview_fixture(tmp_path):
    root, original = source(tmp_path)
    vault = tmp_path / "vault"
    save_sources(vault, {"roots": [str(root)], "exclusions": []})
    return vault, build_preview(vault), original


def test_pinned_refresh_reads_only_metadata_and_returns_no_excerpts(preview_fixture, monkeypatch):
    from selfos.app.preview_estimates import refresh_preview_estimate
    vault, preview, original = preview_fixture
    original.unlink()
    monkeypatch.setattr("selfos.app.onboarding.resolve_preview", lambda *a: pytest.fail("Resolved originals"))
    result = refresh_preview_estimate(vault, "local", preview["id"])
    assert result["status"] == "ready"
    assert result["selected_parts"] == 1
    assert "sessions" not in result and "excerpts" not in result
    save_sources(vault, {"roots": [], "exclusions": []})
    assert refresh_preview_estimate(vault, "local", preview["id"])["status"] == "stale"


@pytest.mark.parametrize("kind,identity", [("bad", "a" * 32), ("local", "../other"), ("local", "a" * 31)])
def test_pinned_refresh_rejects_invalid_identity(tmp_path, kind, identity):
    from selfos.app.preview_estimates import refresh_preview_estimate
    with pytest.raises(ValueError):
        refresh_preview_estimate(tmp_path, kind, identity)


def effective_token(preview, project=None):
    session = preview["sessions"][0]
    return (digest([project or session["project_id"], session["session_id"], session["part"]]),
            hashlib.sha256((session["fingerprint"] + preview["policy_hash"]).encode()).hexdigest())


def test_upload_refresh_uses_current_allowance_and_corrupt_budget_is_unknown(tmp_path):
    from selfos.app.uploads import upload_preview
    from selfos.app.preview_estimates import refresh_preview_estimate
    from selfos.app.budget import save_budget
    from selfos.storage.usage import RequestUsage
    from tests.test_upload_organization import uploaded
    vault=tmp_path/'vault';doc=uploaded(vault);preview=upload_preview(vault,[doc['id']])
    usage=RequestUsage(vault,preview['id'],12)
    usage.claim()
    save_budget(vault,tmp_path,dict(max_requests=1))
    assert refresh_preview_estimate(vault,'upload',preview['id'])['remaining_requests']==0
    (vault/'.knowledge_budget.json').write_text('{broken',encoding='utf-8')
    result=refresh_preview_estimate(vault,'upload',preview['id'])
    assert result['remaining_requests'] is None and 'request_allowance_unknown' in result['diagnostics']


@pytest.mark.parametrize('name', ['.knowledge_settings.json','.selfos-model.json','.env'])
def test_refresh_rejects_oversized_configuration_before_unbounded_read(tmp_path,name):
    from selfos.app.uploads import upload_preview
    from selfos.app.preview_estimates import refresh_preview_estimate
    from tests.test_upload_organization import uploaded
    vault=tmp_path/'vault';preview=upload_preview(vault,[uploaded(vault)['id']])
    root=vault if name=='.knowledge_settings.json' else tmp_path
    (root/name).write_bytes(b' '* (65536+1))
    result=refresh_preview_estimate(vault,'upload',preview['id'])
    assert result['status']=='unavailable' and result['reason']=='invalid_configuration'


@pytest.mark.parametrize('name', ['.knowledge_settings.json','.selfos-model.json','.env'])
def test_refresh_does_not_follow_configuration_redirects(tmp_path,name):
    from selfos.app.uploads import upload_preview
    from selfos.app.preview_estimates import refresh_preview_estimate
    from tests.test_upload_organization import uploaded
    vault=tmp_path/'app/vault';preview=upload_preview(vault,[uploaded(vault)['id']])
    outside=tmp_path/'outside';outside.write_text('{}',encoding='utf-8')
    root=vault if name=='.knowledge_settings.json' else vault.parent
    path=root/name
    if path.exists():path.unlink()
    try:path.symlink_to(outside)
    except OSError:pytest.skip('Symlinks unavailable')
    result=refresh_preview_estimate(vault,'upload',preview['id'])
    assert result['status']=='unavailable' and result['reason']=='invalid_configuration'


def checkpoint(vault, preview, folder="checkpoint", candidate=None, fingerprint=None):
    key, current = effective_token(preview)
    path = vault / ".knowledge_rebuild" / folder / ".knowledge_pipeline.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(policy=load_settings(vault), cache={key: fingerprint or current},
        summaries={key: candidate if candidate is not None else {"project": None, "lessons": []}})), encoding="utf-8")
    return path


def test_estimate_does_not_read_sources_call_provider_or_write_metadata(preview_fixture, monkeypatch):
    from selfos.app.preview_estimates import estimate_preview
    vault, preview, original = preview_fixture
    before = {path: path.read_bytes() for path in vault.rglob("*") if path.is_file()}
    opened = []
    original_open = Path.open
    def guarded_open(path, *args, **kwargs):
        assert path.resolve() != original.resolve(), "Estimate read a conversation original"
        opened.append(path)
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr("selfos.providers.client.request_opener", lambda *a, **k: pytest.fail("Estimate called a model"))
    with monkeypatch.context() as context:
        context.setattr(Path, "open", guarded_open)
        result = estimate_preview(vault, preview, remaining_requests=12)
    assert result["status"] == "ready" and result["new_extraction_parts"] == 1
    assert result["remaining_requests"] == 12 and result["source_freshness"] == "not_rechecked"
    assert {path: path.read_bytes() for path in vault.rglob("*") if path.is_file()} == before
    assert not any(path.suffix == ".jsonl" for path in opened)


def test_completed_real_synthetic_import_matches_estimated_published_cache(preview_fixture):
    from selfos.app.preview_estimates import estimate_preview
    from selfos.app.knowledge import run_knowledge
    vault, preview, _ = preview_fixture
    assert run_knowledge(vault, sample_id=preview["id"], summarize=summarize, refine=refine)["installed"]
    result = estimate_preview(vault, preview, remaining_requests=12)
    assert result["published_parts"] == 1 and result["new_extraction_parts"] == 0
    assert result["new_extraction_source_tokens"] == {"low": 0, "high": 0}


def test_saved_summary_reuse_requires_effective_fingerprint_and_valid_output(preview_fixture):
    from selfos.app.preview_estimates import estimate_preview
    vault, preview, _ = preview_fixture
    path = checkpoint(vault, preview)
    assert estimate_preview(vault, preview)["saved_extraction_parts"] == 1
    path.unlink()
    checkpoint(vault, preview, folder="bad", candidate={"project": "invalid", "lessons": []})
    result = estimate_preview(vault, preview)
    assert result["saved_extraction_parts"] == 0 and result["new_extraction_parts"] == 1


def test_alias_mapping_matches_pipeline_published_identity(preview_fixture):
    from selfos.app.preview_estimates import estimate_preview
    vault, preview, _ = preview_fixture
    old = preview["sessions"][0]["project_id"]
    key, fingerprint = effective_token(preview, project="canonical-project")
    (vault / ".knowledge_pipeline.json").write_text(json.dumps(dict(
        project_aliases={old: "canonical-project"}, cache={key: fingerprint})), encoding="utf-8")
    assert estimate_preview(vault, preview)["published_parts"] == 1


@pytest.mark.parametrize("change", ["selection", "policy"])
def test_changed_receipt_scope_is_stale_not_a_current_estimate(preview_fixture, change):
    from selfos.app.preview_estimates import estimate_preview
    vault, preview, original = preview_fixture
    if change == "selection":
        save_sources(vault, {"roots": [str(original.parent)], "exclusions": [str(original)]})
    else:
        save_settings(vault, {"detail": "concise"})
    result = estimate_preview(vault, preview)
    assert result["status"] == "stale" and "selected_source_tokens" not in result


def test_source_change_is_left_to_existing_explicit_start_validation(preview_fixture):
    from selfos.app.preview_estimates import estimate_preview
    vault, preview, original = preview_fixture
    original.write_text(original.read_text() + "\n{}", encoding="utf-8")
    result = estimate_preview(vault, preview)
    assert result["status"] == "ready" and result["source_freshness"] == "not_rechecked"
    with pytest.raises(ValueError):
        resolve_preview(vault, preview["id"])


def test_bounded_or_corrupt_checkpoint_reads_leave_work_unknown(preview_fixture, monkeypatch):
    import selfos.app.preview_estimates as estimates
    vault, preview, _ = preview_fixture
    for index in range(3):
        checkpoint(vault, preview, folder=str(index))
    monkeypatch.setattr(estimates, "MAX_CHECKPOINTS", 2)
    result = estimates.estimate_preview(vault, preview)
    assert result["status"] == "ready" and not result["checkpoint_complete"]
    assert result["new_extraction_parts"] is None and result["selected_source_tokens"] is not None
    assert "checkpoint_lookup_bounded" in result["diagnostics"]
    (vault / ".knowledge_pipeline.json").write_text("not JSON", encoding="utf-8")
    result = estimates.estimate_preview(vault, preview)
    assert result["published_parts"] is None and "checkpoint_metadata_invalid" in result["diagnostics"]


def test_oversized_canonical_metadata_is_not_read_in_full(preview_fixture, monkeypatch):
    import selfos.app.preview_estimates as estimates
    vault, preview, _ = preview_fixture
    (vault / ".knowledge_pipeline.json").write_text(json.dumps(dict(cache={}, extra="x" * 1000)), encoding="utf-8")
    monkeypatch.setattr(estimates, "METADATA_FILE_LIMIT", 128)
    result = estimates.estimate_preview(vault, preview)
    assert not result["checkpoint_complete"] and result["new_extraction_parts"] is None
    assert result["metadata_bytes_read"] <= 129


@pytest.mark.parametrize('invalid_last',[True,False])
def test_existing_summary_winner_order_matches_actual_organizer(preview_fixture,monkeypatch,invalid_last):
    from selfos.app.preview_estimates import estimate_preview
    from selfos.app.knowledge_status import _saved_summaries
    from selfos.knowledge.projects import validate_summary
    vault, preview, _ = preview_fixture
    checkpoint(vault, preview, folder="a")
    checkpoint(vault, preview, folder="b", candidate={"project": "invalid", "lessons": []})
    # Real files, but explicitly exercise both valid directory orders. Filesystem
    # iteration is not alphabetical and differs across operating systems.
    import os
    from contextlib import contextmanager
    native_scandir=os.scandir
    native_glob=Path.glob
    @contextmanager
    def ordered_scandir(path):
        with native_scandir(path) as entries:
            rows=list(entries)
        if Path(path)==vault/'.knowledge_rebuild':
            rows.sort(key=lambda entry:entry.name,reverse=not invalid_last)
        yield iter(rows)
    monkeypatch.setattr(os,'scandir',ordered_scandir)
    def ordered_glob(path, pattern):
        rows=list(native_glob(path, pattern))
        if path==vault/'.knowledge_rebuild' and pattern=='*/.knowledge_pipeline.json':
            rows.sort(key=lambda entry:entry.parent.name,reverse=not invalid_last)
        return iter(rows)
    # Python 3.10 pathlib need not use the patched os.scandir. Pin both consumers.
    monkeypatch.setattr(Path,'glob',ordered_glob)
    candidates = _saved_summaries(vault, load_settings(vault), lambda: False)
    if invalid_last:
        with pytest.raises(ValueError):
            validate_summary(candidates[effective_token(preview)], preview["sessions"][0])
    else:
        validate_summary(candidates[effective_token(preview)], preview["sessions"][0])
    assert estimate_preview(vault, preview)["saved_extraction_parts"] == (0 if invalid_last else 1)


def test_onboarding_response_includes_estimate_without_changing_sealed_receipt(preview_fixture):
    from selfos.app.onboarding import onboarding_action
    from selfos.storage.onboarding import read_metadata
    vault, _, _ = preview_fixture
    result = onboarding_action(vault, vault.parent, {"action": "preview"})
    assert result["preview"]["workload"]["status"] == "ready"
    assert result["preview"]["workload"]["remaining_requests"] == 12
    stored = read_metadata(vault, ".knowledge_onboarding/previews/" + result["preview"]["id"] + ".json", max_bytes=2 * 1024 * 1024)
    assert "workload" not in stored


def test_upload_response_estimates_only_selected_parts_not_outer_cached_total(tmp_path):
    from selfos.app.uploads import upload_preview, organize_uploads
    from selfos.app.upload_preview import resolve_upload_preview
    from tests.test_upload_organization import uploaded
    vault = tmp_path / "vault"
    doc = uploaded(vault)
    preview = upload_preview(vault, [doc["id"]])
    assert preview["workload"]["scope"] == "selected_upload" and preview["workload"]["new_extraction_parts"] == 1
    assert "workload" not in resolve_upload_preview(vault, preview["id"])
    assert organize_uploads(vault, preview["id"], summarize=summarize, refine=refine)["installed"]
    cached = upload_preview(vault, [doc["id"]])
    assert cached["cached_parts"] > 0 and not cached["sessions"]
    assert cached["workload"]["selected_parts"] == cached["workload"]["published_parts"] == 0


def test_native_public_preview_adds_estimate_and_request_cap(preview_fixture, monkeypatch):
    import selfos.app.harness_imports as imports
    vault, preview, _ = preview_fixture
    monkeypatch.setattr(imports, "_prepare_native", lambda *a, **k: preview)
    result = imports.prepare_native(vault, {"kind": "opencode_database", "path": "synthetic.db"})
    assert result["workload"]["status"] == "ready" and result["workload"]["remaining_requests"] == 12
    assert result["workload"]["new_extraction_parts"] == 1
    assert "workload" not in preview


def test_internal_checkpoint_link_matches_organizer_reuse(preview_fixture):
    from selfos.app.preview_estimates import estimate_preview
    from selfos.app.knowledge_status import _saved_summaries
    vault, preview, _ = preview_fixture
    stored = checkpoint(vault, preview)
    target = vault / "internal-checkpoint"
    target.mkdir()
    moved = target / ".knowledge_pipeline.json"
    stored.replace(moved)
    link = vault / ".knowledge_rebuild" / "linked"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("This host cannot create directory symlinks")
    assert effective_token(preview) in _saved_summaries(vault, load_settings(vault), lambda: False)
    assert estimate_preview(vault, preview)["saved_extraction_parts"] == 1

"""Selected-work estimates distinguish cached extraction from later model work."""
import copy

import pytest
from selfos.knowledge.identity import digest


def part(name, text, fingerprint=None):
    return dict(project_id="synthetic", session_id=name, part=0,
                fingerprint=fingerprint or digest(text), messages=[dict(text=text)])


def test_published_saved_and_duplicate_parts_have_distinct_work_counts():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    published, saved, fresh = part("a", "a" * 6), part("b", "b" * 12), part("c", "c" * 24)
    parts = [published, saved, fresh, copy.deepcopy(fresh)]
    before = copy.deepcopy(parts)
    result = estimate_selected_work(parts, published={digest(["synthetic", "a", 0]): published["fingerprint"]},
        saved={(digest(["synthetic", "b", 0]), saved["fingerprint"])}, checkpoint_complete=True, remaining_requests=8)
    assert parts == before
    assert result["selected_parts"] == 4 and result["unique_parts"] == 3 and result["duplicate_parts"] == 1
    assert result["published_parts"] == 1 and result["saved_extraction_parts"] == 1
    assert result["pending_parts"] == 2 and result["new_extraction_parts"] == 1
    assert result["selected_source_tokens"] == {"low": 7, "high": 21}
    assert result["new_extraction_source_tokens"] == {"low": 4, "high": 12}
    assert result["remaining_requests"] == 8 and result["later_model_calls"] is None
    assert result["scope"] == "selected_preview" and result["source_freshness"] == "not_rechecked"
    assert not result["exact_tokens"] and not result["includes_prompts_output_or_reviews"]
    assert not any("price" in key or "cost" in key for key in result)


def test_changed_fingerprint_is_not_a_reusable_checkpoint():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    current = part("a", "changed")
    result = estimate_selected_work([current], published={digest(["synthetic", "a", 0]): digest("old")},
        saved={(digest(["synthetic", "a", 0]), digest("old"))}, checkpoint_complete=True)
    assert result["published_parts"] == result["saved_extraction_parts"] == 0
    assert result["pending_parts"] == result["new_extraction_parts"] == 1


def test_incomplete_checkpoint_lookup_reports_unknown_instead_of_zero_reuse():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    result = estimate_selected_work([part("a", "a" * 12)], checkpoint_complete=False)
    for key in ("published_parts", "saved_extraction_parts", "pending_parts", "new_extraction_parts", "new_extraction_source_tokens"):
        assert result[key] is None
    assert result["selected_source_tokens"] == {"low": 2, "high": 6}
    assert not result["checkpoint_complete"] and result["remaining_requests"] is None


def test_empty_selected_preview_has_no_work_even_when_history_is_unknown():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    result = estimate_selected_work([], checkpoint_complete=False, remaining_requests=0)
    assert result["pending_parts"] == result["new_extraction_parts"] == 0
    assert result["selected_source_tokens"] == result["new_extraction_source_tokens"] == {"low": 0, "high": 0}


def test_source_only_heuristic_uses_utf8_and_never_claims_tokenizer_exactness():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    result = estimate_selected_work([part("a", "测试" * 3)], published={}, saved=set(), checkpoint_complete=True)
    assert result["selected_source_tokens"] == {"low": 3, "high": 9}
    assert result["token_basis"] == "source_excerpt_utf8_heuristic_v1"
    assert result["later_model_calls"] is None


@pytest.mark.parametrize("allowance", [-1, True, 10001, "12"])
def test_invalid_request_allowance_is_rejected(allowance):
    from selfos.knowledge.workload_estimates import estimate_selected_work
    with pytest.raises(ValueError):
        estimate_selected_work([], remaining_requests=allowance)


def test_oversized_or_malformed_selection_is_not_silently_truncated():
    from selfos.knowledge.workload_estimates import estimate_selected_work
    for selection in ([part(str(index), "x") for index in range(65)], [part("a", "x" * (2 * 1024 * 1024 + 1))],
                      [dict(project_id="p", session_id="s", fingerprint="invalid", messages=[])],
                      [dict(part("a", "text"), messages=[dict(text=3)])]):
        with pytest.raises(ValueError):
            estimate_selected_work(selection)

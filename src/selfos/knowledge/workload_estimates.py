"""Pure selected-excerpt estimates, separate from measured provider usage."""
import re

from selfos.knowledge.identity import digest

MAX_PARTS = 64
MAX_TEXT_BYTES = 2 * 1024 * 1024
_HASH = re.compile(r"[a-f0-9]{64}\Z")


def _hash(value):
    return isinstance(value, str) and bool(_HASH.fullmatch(value))


def _range(size):
    # A rough excerpt heuristic, not a tokenizer result or guaranteed bound.
    return {"low": (size + 5) // 6, "high": (size + 1) // 2}


def estimate_selected_work(parts, *, published=None, saved=None, checkpoint_complete=False,
                           remaining_requests=None, scope="selected_preview"):
    if not isinstance(parts, (list, tuple)) or len(parts) > MAX_PARTS:
        raise ValueError("Selected estimate exceeds part limit")
    if type(checkpoint_complete) is not bool or scope not in ("selected_preview", "selected_upload"):
        raise ValueError("Invalid selected estimate scope")
    if remaining_requests is not None and (type(remaining_requests) is not int or not 0 <= remaining_requests <= 10000):
        raise ValueError("Invalid remaining request allowance")
    published = {} if published is None else published
    saved = set() if saved is None else saved
    if not isinstance(published, dict) or any(not _hash(key) or not _hash(value) for key, value in published.items()):
        raise ValueError("Invalid published checkpoint identities")
    if not isinstance(saved, (set, frozenset)) or any(
            not isinstance(token, tuple) or len(token) != 2 or not all(_hash(value) for value in token) for token in saved):
        raise ValueError("Invalid saved extraction identities")
    unique, total_bytes = {}, 0
    for item in parts:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key] for key in ("project_id", "session_id")):
            raise ValueError("Invalid selected part identity")
        number = item.get("part", 0)
        if type(number) is not int or number < 0 or not _hash(item.get("fingerprint")):
            raise ValueError("Invalid selected part fingerprint")
        messages = item.get("messages")
        if not isinstance(messages, list):
            raise ValueError("Invalid selected part messages")
        size = 0
        for message in messages:
            if not isinstance(message, dict) or not isinstance(message.get("text"), str):
                raise ValueError("Invalid selected excerpt")
            size += len(message["text"].encode("utf-8"))
            if size + total_bytes > MAX_TEXT_BYTES:
                raise ValueError("Selected estimate exceeds excerpt limit")
        total_bytes += size
        token = (digest([item["project_id"], item["session_id"], number]), item["fingerprint"])
        # Matches the pipeline's part identity and fingerprint deduplication.
        unique.setdefault(token, size)
    selected_size = sum(unique.values())
    known = checkpoint_complete or not unique
    published_count = saved_count = new_count = new_size = 0
    if known:
        for (key, fingerprint), size in unique.items():
            if published.get(key) == fingerprint:
                published_count += 1
            elif (key, fingerprint) in saved:
                saved_count += 1
            else:
                new_count += 1
                new_size += size
    return {
        "scope": scope, "selected_parts": len(parts), "unique_parts": len(unique),
        "duplicate_parts": len(parts) - len(unique), "checkpoint_complete": checkpoint_complete,
        "published_parts": published_count if known else None,
        "saved_extraction_parts": saved_count if known else None,
        "pending_parts": len(unique) - published_count if known else None,
        "new_extraction_parts": new_count if known else None,
        "selected_source_tokens": _range(selected_size),
        "new_extraction_source_tokens": _range(new_size) if known else None,
        "remaining_requests": remaining_requests, "later_model_calls": None,
        "source_freshness": "not_rechecked", "token_basis": "source_excerpt_utf8_heuristic_v1",
        "exact_tokens": False, "includes_prompts_output_or_reviews": False,
    }

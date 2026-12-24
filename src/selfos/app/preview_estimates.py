"""Read-only estimates for pinned previews, with bounded checkpoint lookup."""
import copy
import hashlib
import json
import os
import re
from pathlib import Path

from selfos.knowledge.identity import digest
from selfos.knowledge.settings import policy_hash
from selfos.knowledge.projects import validate_summary
from selfos.knowledge.workload_estimates import estimate_selected_work
from selfos.sources.selection import load_sources
from selfos.storage.settings import load_settings

MAX_CHECKPOINTS = 64
METADATA_FILE_LIMIT = 4 * 1024 * 1024
METADATA_TOTAL_LIMIT = 8 * 1024 * 1024
CONFIG_FILE_LIMIT = 65536
_HASH = re.compile(r"[a-f0-9]{64}\Z")


def _hash(value):
    return isinstance(value, str) and bool(_HASH.fullmatch(value))


def refresh_preview_estimate(vault, kind, identity):
    """Refresh derived numbers without resolving or rescanning original sources."""
    if kind not in ("local", "upload", "native") or not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{32}", identity):
        raise ValueError("Invalid preview identity")
    if kind == "upload":
        from selfos.app.upload_preview import _path
        with _path(vault, identity).open("rb") as stream:
            raw = stream.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Preview exceeds local limit")
        preview = json.loads(raw)
    else:
        from selfos.storage.onboarding import read_metadata
        folder = ".knowledge_onboarding" if kind == "local" else ".knowledge_harness"
        preview = read_metadata(vault, f"{folder}/previews/{identity}.json", max_bytes=2 * 1024 * 1024)
    scope = "selected_upload" if kind == "upload" else "selected_preview"
    if not isinstance(preview, dict) or preview.get("id") != identity:
        return {"status": "unavailable", "reason": "invalid_preview", "scope": scope}
    return estimate_preview(vault, preview, scope=scope, source_kind=kind)


class _Lookup:
    def __init__(self, vault):
        self.vault = Path(vault).resolve()
        self.bytes_read = 0
        self.complete = True
        self.diagnostics = set()

    def fail(self, code):
        self.complete = False
        self.diagnostics.add(code)

    def config_text(self, path):
        path = Path(path)
        root = self.vault if path.name == '.knowledge_settings.json' else self.vault.parent
        if path.name not in ('.knowledge_settings.json', '.selfos-model.json', '.env') or path.parent != root or not path.resolve().is_relative_to(root):
            raise ValueError('Configuration path escapes its root')
        before = path.stat()
        cap = min(CONFIG_FILE_LIMIT, METADATA_TOTAL_LIMIT - self.bytes_read)
        if cap <= 0 or before.st_size > cap:
            raise ValueError('Configuration exceeds local limit')
        with path.open('rb') as stream:
            raw = stream.read(cap + 1)
        self.bytes_read += len(raw)
        after = path.stat()
        if len(raw) > cap or (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError('Configuration changed while reading')
        return raw.decode('utf-8')

    def read(self, path):
        try:
            if not path.resolve().is_relative_to(self.vault):
                raise ValueError("Checkpoint path escapes vault")
            if not path.exists():
                return {}
            left = METADATA_TOTAL_LIMIT - self.bytes_read
            if left <= 0:
                self.fail("checkpoint_lookup_bounded")
                return None
            cap = min(METADATA_FILE_LIMIT, left)
            before = path.stat()
            with path.open("rb") as stream:
                raw = stream.read(cap + 1)
            self.bytes_read += len(raw)
            after = path.stat()
            if len(raw) > cap:
                self.fail("checkpoint_lookup_bounded")
                return None
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise ValueError("Checkpoint changed while reading")
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("Checkpoint is not an object")
            return value
        except (OSError, ValueError, UnicodeError):
            self.fail("checkpoint_metadata_invalid")
            return None

    def snapshots(self):
        folder = self.vault / ".knowledge_rebuild"
        try:
            if not folder.resolve().is_relative_to(self.vault):
                raise ValueError("Checkpoint folder escapes vault")
            if not folder.exists():
                return
            # Preserve the organizer's natural scan order; a later stored
            # summary for the same token replaces its previous candidate.
            with os.scandir(folder) as entries:
                for index, entry in enumerate(entries):
                    if index >= MAX_CHECKPOINTS:
                        self.fail("checkpoint_lookup_bounded")
                        break
                    if self.bytes_read >= METADATA_TOTAL_LIMIT:
                        self.fail("checkpoint_lookup_bounded")
                        break
                    if entry.is_dir(follow_symlinks=False) or entry.is_symlink():
                        yield self.read(Path(entry.path) / ".knowledge_pipeline.json")
        except (OSError, ValueError):
            self.fail("checkpoint_metadata_invalid")


def _cache(value, lookup):
    result = value.get("cache", {})
    if not isinstance(result, dict) or any(not _hash(key) or not _hash(fingerprint) for key, fingerprint in result.items()):
        lookup.fail("checkpoint_metadata_invalid")
        return {}
    return result


def _sessions(preview, policy, aliases):
    result = copy.deepcopy(preview["sessions"])
    # Mirrors scoped preparation in app.knowledge, before its cache lookup.
    for session in result:
        session["project_id"] = aliases.get(session["project_id"], session["project_id"])
        if not session.get("partial_input"):
            session["fingerprint"] = digest(["onboarding-partial-v1", session["fingerprint"]])
            session["partial_input"] = True
        session["fingerprint"] = hashlib.sha256((session["fingerprint"] + policy).encode()).hexdigest()
    return result


def estimate_preview(vault, preview, *, remaining_requests=None, scope="selected_preview", source_kind=None):
    vault = Path(vault).resolve()
    source_kind = source_kind or ("upload" if scope == "selected_upload" else "local")
    if source_kind not in ("local", "upload", "native") or (source_kind == "upload") != (scope == "selected_upload"):
        return {"status": "unavailable", "reason": "invalid_preview", "scope": scope}
    if (not isinstance(preview, dict) or preview.get("version") != 1
            or not isinstance(preview.get("id"), str) or not re.fullmatch(r"[a-f0-9]{32}", preview["id"])):
        return {"status": "unavailable", "reason": "invalid_preview", "scope": scope}
    lookup = _Lookup(vault)
    try:
        settings = load_settings(vault, read_text=lookup.config_text)
        policy = policy_hash(settings)
        sources = load_sources(vault)
        selection = digest(sources)
        if scope == "selected_upload":
            from selfos.app.budget import config_identity
            from selfos.providers.settings import load_config
            selection = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
            identity = config_identity(load_config(vault.parent, read_text=lookup.config_text))
            if preview.get("model_identity") != identity:
                return {"status": "stale", "reason": "settings_changed", "scope": scope}
    except (OSError, ValueError, TypeError, KeyError):
        return {"status": "unavailable", "reason": "invalid_configuration", "scope": scope}
    if preview.get("policy_hash") != policy or preview.get("selection_hash") != selection:
        return {"status": "stale", "reason": "settings_changed", "scope": scope}
    try:
        # Validate the bounded raw receipt before copying/preparing identities.
        estimate_selected_work(preview.get("sessions"), scope=scope)
    except (ValueError, TypeError):
        return {"status": "unavailable", "reason": "invalid_preview", "scope": scope}
    state = lookup.read(vault / ".knowledge_pipeline.json") or {}
    aliases = state.get("project_aliases", {})
    if not isinstance(aliases, dict) or any(not isinstance(key, str) or not isinstance(value, str) or not value for key, value in aliases.items()):
        lookup.fail("checkpoint_metadata_invalid")
        aliases = {}
    sessions = _sessions(preview, policy, aliases)
    published = _cache(state, lookup)
    selected = {(digest([session["project_id"], session["session_id"], session.get("part", 0)]), session["fingerprint"]): session for session in sessions}
    candidates = {}
    for snapshot in lookup.snapshots():
        if not snapshot:
            continue
        try:
            if not snapshot.get("policy") or policy_hash(snapshot["policy"]) != policy:
                continue
        except (ValueError, TypeError, KeyError, AttributeError):
            lookup.fail("checkpoint_metadata_invalid")
            continue
        cache = _cache(snapshot, lookup)
        summaries = snapshot.get("summaries", {})
        if not isinstance(summaries, dict):
            lookup.fail("checkpoint_metadata_invalid")
            continue
        for key, fingerprint in cache.items():
            token = (key, fingerprint)
            if token in selected and isinstance(summaries.get(key), dict):
                candidates[token] = summaries[key]
    saved = set()
    for token, candidate in candidates.items():
        try:
            validate_summary(candidate, selected[token])
            saved.add(token)
        except (ValueError, TypeError, KeyError, AttributeError):
            # The organizer rejects this candidate and generates a new summary.
            continue
    if remaining_requests is None:
        try:
            if source_kind in ("upload", "native"):
                from selfos.storage.usage import RequestUsage
                if source_kind == "native":
                    from selfos.app.budget import read_budget
                    limit = min(12, read_budget(vault, vault.parent)["max_requests"])
                else:
                    from selfos.app.budget import read_budget
                    limit = min(preview["budget_limit"], read_budget(vault, vault.parent)["max_requests"])
                remaining_requests = RequestUsage(vault, preview["id"], limit).status()["remaining"]
            else:
                from selfos.storage.onboarding import SampleBudget
                remaining_requests = SampleBudget(vault, preview["id"]).status()["remaining"]
        except (ValueError, OSError, RuntimeError, KeyError):
            lookup.diagnostics.add("request_allowance_unknown")
    result = estimate_selected_work(sessions, published=published, saved=saved,
        checkpoint_complete=lookup.complete, remaining_requests=remaining_requests, scope=scope)
    return {**result, "status": "ready", "diagnostics": sorted(lookup.diagnostics), "metadata_bytes_read": lookup.bytes_read}

"""Source snapshots are checked inside the provider transport scope, not just previews."""
import pytest


def test_input_change_inside_callback_is_rejected_at_transport_boundary():
    from selfos.app.privacy import input_guard_scope, check_request_scope
    changed=False
    def guard():
        if changed: raise ValueError('Scheduled input changed')
    with input_guard_scope(guard):
        changed=True
        with pytest.raises(ValueError,match='changed'):check_request_scope()
    check_request_scope()


def test_failed_initial_guard_restores_previous_context():
    from selfos.app.privacy import input_guard_scope, check_request_scope
    def guard():raise ValueError('stale')
    with pytest.raises(ValueError,match='stale'):
        with input_guard_scope(guard):pytest.fail('entered stale scope')
    check_request_scope()

from selfos.web.rendering.product_layout import simplify_dashboard


def test_dismissal_is_single_top_right_control_outside_form():
    page='<html><head></head><body><dialog id="model-settings"><h2>Model</h2><form><button type="submit">Save</button><button type="button" data-selfos-action="settings.model-close" data-i18n="ui.model.close">Close</button></form></dialog></body></html>'
    result=simplify_dashboard(page)
    assert 'class="selfos-dismiss"' in result
    assert result.index('class="selfos-dismiss"') < result.index('<form>')
    assert 'data-i18n-aria-label="ui.model.close"' in result
    assert '>Save</button>' in result


def test_home_hides_owned_life_grid_and_links_separate_page():
    page='<html><head></head><body><a class="knowledge-overall" href="#dimension-cards">Overall</a><div class="grid"><div class="card" data-key="health">Health</div></div></body></html>'
    result=simplify_dashboard(page)
    assert 'href="/life"' in result
    assert 'data-selfos-life-panel' in result


def test_custom_grid_and_cancel_are_preserved():
    custom='<div class="grid" id="custom"><p>My projects</p></div>'
    cancel='<button data-selfos-action="jobs.close" data-i18n="ui.dashboard.cancel">Cancel</button>'
    result=simplify_dashboard('<html><head></head><body>'+custom+cancel+'</body></html>')
    assert custom in result
    assert cancel in result


def test_generated_footer_removed_but_custom_footer_preserved():
    owned='<footer>SelfOS · <span>Source</span>: vault/ · <a href="vault/90_Inbox/">View digest</a></footer>'
    custom='<footer id="my-footer">My footer</footer>'
    result=simplify_dashboard('<html><head></head><body>'+owned+custom+'</body></html>')
    assert 'View digest' not in result
    assert custom in result


def test_legacy_dimension_modal_has_independent_dismissal():
    result=simplify_dashboard('<html><head></head><body><div class="modal-backdrop" id="dim-modal"><div class="modal dim-modal"><button data-selfos-action="dimensions.discuss">Discuss</button></div></div></body></html>')
    assert 'data-selfos-action="dimensions.close"' in result
    assert 'data-selfos-action="dimensions.discuss"' in result


def test_inert_and_foreign_dialogs_remain_unchanged():
    for custom in ('<dialog inert id="custom"><button data-i18n="search.close">Keep custom Close</button></dialog>', '<dialog id="custom"><button data-i18n="search.close">Keep custom Close</button></dialog>', '<dialog inert id="model-settings"><button data-i18n="ui.model.close">Keep inert</button></dialog>'):
        assert custom in simplify_dashboard('<html><head></head><body>'+custom+'</body></html>')


def test_timeline_x_uses_localized_accessible_name():
    result=simplify_dashboard('<html><head></head><body><dialog id="project-timeline"><button id="pt-close" data-selfos-action="timeline.close"></button></dialog></body></html>')
    assert 'data-i18n-aria-label="timeline.close"' in result


def test_progress_has_dismissal_separate_from_stop():
    result=simplify_dashboard('<html><head></head><body><div id="progress-modal" class="modal-backdrop"><div class="modal"><button data-selfos-action="jobs.stop">Stop</button></div></div></body></html>')
    assert 'data-selfos-action="jobs.hide-progress"' in result
    assert 'data-selfos-action="jobs.stop"' in result

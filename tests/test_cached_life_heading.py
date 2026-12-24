"""Customized cached grids must not be relabeled or lose original markup."""
import pytest
from selfos.web.rendering.product_layout import simplify_dashboard
from selfos.web.rendering.refresh import refresh_dashboard
from tests.test_product_layout import Controls

CARD='<div class="card" data-key="health" data-score="7">Synthetic health</div>'
HEADING='<h2 id="life-heading" class="product-life-heading" data-i18n="product.life">Life overview</h2>'
CUSTOM_BEFORE='<div class="grid" id="custom-before"><p>Custom projects</p><button id="custom-button">Keep</button></div>'
CUSTOM_AFTER='<div class="grid" id="custom-after"><script data-selfos-module="custom">window.keep=true;</script><p>Custom gallery</p></div>'


def test_public_refresh_legacy_overall_targets_real_life_grid():
    custom='<div class="grid"><p>Custom projects</p></div>'
    hero='<div class="hero"><div class="overall"><span id="overall-title">Overall</span></div>  </div>\n'
    note='<textarea id="note"><div class="grid" id="dimension-cards">Example only</div></textarea>'
    page='<html><head></head><body>'+hero+note+custom+'<div class="grid" id="my-life-grid">'+CARD+'</div></body></html>'
    for _ in range(3):
        page=refresh_dashboard(page)
        assert custom in page
        assert note in page
        assert page.index(custom)<page.index('<h2 id="life-heading"')<page.index('Synthetic health')
        assert page.count('<span id="dimension-cards" data-selfos-life-anchor')==1


@pytest.mark.parametrize('tag',['textarea','title','template'])
def test_inert_grid_examples_are_preserved_and_do_not_claim_live_target(tag):
    custom='<'+tag+' id="custom-note"><div class="grid" id="dimension-cards">My example</div></'+tag+'>'
    page=simplify_dashboard('<html><head></head><body>'+custom+'<div class="grid" id="my-life-grid">'+CARD+'</div></body></html>')
    assert custom in page
    assert page.index(custom)<page.index('<h2 id="life-heading"')<page.index(CARD)
    assert '<span id="dimension-cards" data-selfos-life-anchor' in page


@pytest.mark.parametrize('custom',[HEADING.replace('</h2>','<!-- user annotation --></h2>'),'<span id="dimension-cards" data-selfos-life-anchor tabindex="-1"><!-- user annotation --></span>'])
def test_comment_customized_owned_markup_is_preserved(custom):
    page=simplify_dashboard('<html><head></head><body>'+HEADING+custom+'<div class="grid" id="my-life-grid">'+CARD+'</div></body></html>')
    assert custom in page


@pytest.mark.parametrize('identity',['dimension-cards',None,'my-life-grid'])
def test_only_owned_or_unique_legacy_grid_has_heading_and_navigation(identity):
    attrs='' if identity is None else ' id="'+identity+'"'
    grid='<div class="grid"'+attrs+'>'+CARD+'</div>'
    page='<html><head></head><body><a class="knowledge-overall" href="#dimension-cards">Overall</a>'+CUSTOM_BEFORE+grid+CUSTOM_AFTER+'</body></html>'
    for iteration in range(3):
        previous=page
        page=simplify_dashboard(page)
        parsed=Controls(page)
        assert len(parsed.items.get('life-heading',[]))==1
        assert len(parsed.items.get('dimension-cards',[]))==1
        assert CUSTOM_BEFORE in page and CUSTOM_AFTER in page
        assert page.index(CUSTOM_BEFORE)<page.index('<h2 id="life-heading"')<page.index(CARD)<page.index(CUSTOM_AFTER)
        if identity=='my-life-grid':assert len(parsed.items['my-life-grid'])==1
        if iteration:assert page==previous


def test_exact_generated_duplicate_headings_are_repaired_but_custom_heading_survives():
    custom='<h2 id="custom-heading" class="product-life-heading">Custom heading</h2>'
    page='<html><head></head><body>'+HEADING+CUSTOM_BEFORE+HEADING+'<div class="grid" id="dimension-cards">'+CARD+'</div>'+custom+'</body></html>'
    for _ in range(3):
        page=refresh_dashboard(page)
        assert len(Controls(page).items.get('life-heading',[]))==1
        assert custom in page and CUSTOM_BEFORE in page
        assert page.index(CUSTOM_BEFORE)<page.index('<h2 id="life-heading"')<page.index('Synthetic health')
        assert 'data-score="7"' in page


def test_script_and_comment_heading_strings_do_not_claim_dom_identity():
    custom='<script data-selfos-module="custom">window.example=\'id="life-heading"\';</script><!-- id="life-heading" -->'
    page=simplify_dashboard('<html><head></head><body>'+custom+'<div class="grid" id="dimension-cards">'+CARD+'</div></body></html>')
    assert custom in page and len(Controls(page).items.get('life-heading',[]))==1


def test_ambiguous_legacy_grids_are_not_arbitrarily_relabeled():
    grids='<div class="grid" id="custom-one">'+CARD+'</div><div class="grid" id="custom-two">'+CARD+'</div>'
    page=simplify_dashboard('<html><head></head><body>'+grids+'</body></html>')
    assert grids in page and not Controls(page).items.get('life-heading')


def test_nested_grid_card_belongs_to_nearest_grid_only():
    page='<html><head></head><body><div class="grid" id="custom-wrapper"><p>Keep outer text</p><div class="grid" id="dimension-cards">'+CARD+'</div></div></body></html>'
    page=simplify_dashboard(page)
    assert len(Controls(page).items.get('life-heading',[]))==1
    assert page.index('Keep outer text')<page.index('<h2 id="life-heading"')<page.index(CARD)


def test_custom_reserved_heading_is_preserved_without_duplicate_id():
    custom='<h2 id="life-heading" class="user-heading">My custom section</h2>'
    page=simplify_dashboard('<html><head></head><body>'+custom+'<div class="grid" id="dimension-cards">'+CARD+'</div></body></html>')
    assert custom in page and len(Controls(page).items.get('life-heading',[]))==1


def test_generated_heading_ownership_uses_the_existing_translation_catalog(monkeypatch):
    from selfos.web import i18n
    monkeypatch.setattr(i18n,'catalogs',lambda:dict(locales={
        'en':dict(messages={'product.life':'Your life overview'}),
        'zh-CN':dict(messages={'product.life':'生活概览'})}))
    heading=HEADING.replace('Life overview','Your life overview')
    page=simplify_dashboard('<html><head></head><body>'+heading+CUSTOM_BEFORE+'<div class="grid" id="dimension-cards">'+CARD+'</div></body></html>')
    assert page.index(CUSTOM_BEFORE)<page.index('Your life overview')<page.index(CARD)


def test_serialized_owned_anchor_is_recognized_without_changing_custom_grid():
    anchor='<span tabindex="-1" data-selfos-life-anchor="" id="dimension-cards"></span>'
    grid='<div class="grid" id="my-life-grid">'+CARD+'</div>'
    page=simplify_dashboard('<html><head></head><body>'+HEADING+CUSTOM_BEFORE+anchor+grid+'</body></html>')
    assert len(Controls(page).items['dimension-cards'])==1
    assert page.index(CUSTOM_BEFORE)<page.index('<h2 id="life-heading"')<page.index(CARD)
    assert CARD in page and 'id="my-life-grid" data-selfos-life-panel' in page


@pytest.mark.parametrize('separator',['\u2028','\r'])
@pytest.mark.parametrize('upgrade',[simplify_dashboard,refresh_dashboard])
def test_non_lf_separators_in_custom_scripts_do_not_shift_markup_offsets(separator,upgrade):
    custom='<script data-selfos-module="custom">/* first'+separator+'second */window.note=1;</script>\n'
    page=upgrade('<html><head></head><body>'+custom+'<div class="grid" id="dimension-cards">'+CARD+'</div></body></html>')
    assert custom in page
    assert len(Controls(page).items.get('life-heading',[]))==1
    assert page.index(custom)<page.index('<h2 id="life-heading"')<page.index('Synthetic health')

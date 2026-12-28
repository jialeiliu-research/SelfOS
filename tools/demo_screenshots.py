"""Capture the packaged UI with invented fixtures; never contact a provider."""
import argparse
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def strip_png(path):
    raw = path.read_bytes()
    assert raw[:8] == b'\x89PNG\r\n\x1a\n'
    clean, offset = raw[:8], 8
    while offset < len(raw):
        size = struct.unpack('>I', raw[offset:offset + 4])[0]
        chunk = raw[offset:offset + size + 12]
        if chunk[4:8] in (b'IHDR', b'IDAT', b'IEND'):
            clean += chunk
        offset += size + 12
    path.write_bytes(clean)


def write_inventory(output):
    inventory = {}
    for name in ('knowledge-search.png', 'knowledge-source.png', 'import-center.png'):
        path = output / name
        strip_png(path)
        assert path.stat().st_size < 2_000_000
        raw = path.read_bytes()
        width, height = struct.unpack('>II', raw[16:24])
        assert width <= 3840 and height <= 2160
        assert raw[25] in (2, 6), 'Screenshots must be RGB or RGBA'
        inventory['docs/images/' + name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output / 'reviewed-images.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(inventory, indent=2), flush=True)


def capture(page, selector, path):
    target = page.locator(selector)
    target.scroll_into_view_if_needed()
    bounds = target.bounding_box()
    assert bounds is not None
    viewport = page.viewport_size
    assert bounds['width'] <= viewport['width'] and bounds['height'] <= viewport['height']
    chat = page.locator('#chat-panel').bounding_box()
    if chat:
        overlaps = (bounds['x'] < chat['x'] + chat['width'] and
                    chat['x'] < bounds['x'] + bounds['width'] and
                    bounds['y'] < chat['y'] + chat['height'] and
                    chat['y'] < bounds['y'] + bounds['height'])
        assert not overlaps, 'Floating chat must be outside the screenshot'
    if target.evaluate("el => el.tagName === 'DIALOG'"):
        assert target.evaluate('el => el.scrollHeight <= el.clientHeight + 1'), 'Dialog content must fit without cropping'
    target.screenshot(path=str(path))
    print('Complete capture without chat overlap:', path.name, bounds, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chrome', required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo / 'src'))
    from selfos.web.rendering import dashboard
    from selfos.web.rendering.dashboard_response import dashboard_response
    print('Loaded packaged dashboard', flush=True)
    output = repo / 'docs' / 'images'
    output.mkdir(parents=True, exist_ok=True)
    item = {'id': 'garden-plan', 'category': 'projects', 'title': 'Balcony garden planner',
            'summary': 'Grow basil and tomatoes in six containers. Check sunlight before choosing the final layout.',
            'date': '2026-06-15', 'source_count': 1, 'status': 'in_progress',
            'decisions': ['Use six containers and a weekly watering checklist.'],
            'blockers': ['Measure afternoon sunlight.'],
            'next_steps': ['Record sunlight for three days.'], 'conflict': False}
    source_text = 'Garden planning note (invented): Use six containers for basil and tomatoes. Measure afternoon sunlight for three days before buying seedlings.'
    model = {'provider': 'openai', 'model': 'demo-model', 'base_url': 'https://api.openai.com/v1',
             'proxy_mode': 'direct', 'proxy_url': '', 'proxy_source': 'direct',
             'effective_proxy': {}, 'has_api_key': False}
    center = {'sources': [{'path': 'demo/garden-conversations', 'kind': 'directory', 'available': True,
                          'excluded': False, 'scan': {'scanned_at': '2026-06-15', 'selected_parts': 2}}],
              'uploads': {'items': [{'original_filename': 'garden-plan.md', 'status': 'committed',
                                      'indexed_parts': 1, 'processed_parts': 1}], 'has_more': False},
              'job': {'running': False}, 'model': model, 'diagnostics': [],
              'publication': {'operations': [{'id': 'garden-preview-01', 'status': 'completed', 'published': False}]}}
    with tempfile.TemporaryDirectory(prefix='selfos-demo-') as folder:
        vault = Path(folder) / 'vault'
        vault.mkdir()
        source = dashboard.generate_dashboard(vault).read_bytes()
        html = dashboard_response(source, detail=False).decode('utf-8')
        print('Rendered synthetic dashboard', flush=True)
        def respond(route):
            path = urlsplit(route.request.url).path
            if path == '/':
                return route.fulfill(content_type='text/html', body=html)
            fixtures = {'/__model_settings__': model, '/__knowledge__': {'items': [item], 'total': 1,
                        'filtered_counts': {'projects': 1, 'lessons': 0, 'personal_facts': 0, 'preferences': 0, 'history': 0}},
                        '/__knowledge_summary__': {'counts': {'cards': 1, 'lessons': 0, 'personal_facts': 0, 'preferences': 0, 'history': 0}, 'saved_checkpoints': 1},
                        '/__knowledge_item__': {'item': item, 'sources': [{'id': 'garden-note', 'source': 'garden-planning', 'role': 'user', 'file': 'garden-plan.md'}], 'source_count': 1},
                        '/__knowledge_source__': {'text': source_text}, '/__import_center__': center,
                        '/__knowledge_settings__': {'settings': {'domains': ['life'], 'detail': 'balanced'}, 'counts': {}, 'saved_checkpoints': 1}}
            route.fulfill(content_type='application/json', body=json.dumps(fixtures.get(path, {})))
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=args.chrome)
            print('Launched Chrome', flush=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 2160}, device_scale_factor=1, reduced_motion='reduce')
            page.route('**/*', respond)
            page.goto('http://synthetic.test/', wait_until='domcontentloaded')
            print('Loaded UI', flush=True)
            page.locator('#kb-list .kb-card').first.wait_for()
            page.locator('#kb-tabs').get_by_role('button', name='All knowledge (1)', exact=True).wait_for()
            print('Knowledge counter verified: All knowledge (1)', flush=True)
            # Exercise the actual chat toggle, leaving its compact header below
            # the capture area instead of hiding or editing production UI.
            chat_toggle = page.locator('#chat-collapse-btn')
            if chat_toggle.get_attribute('aria-expanded') == 'false':
                chat_toggle.click()
            chat_toggle.click()
            assert chat_toggle.get_attribute('aria-expanded') == 'false'
            capture(page, '#knowledge-library', output / 'knowledge-search.png')
            page.locator('#kb-search').fill('garden')
            page.locator('#kb-list .kb-card').first.click()
            page.locator('#kb-sources').get_by_role('button', name='Read original source', exact=True).click()
            page.locator('#kb-sources pre').filter(has_text=source_text).wait_for()
            capture(page, '#kb-detail', output / 'knowledge-source.png')
            page.locator('.kb-close').click()
            # The current workspace hides the legacy entry button; use its
            # registered module, also called by overview/settings controls.
            page.evaluate("window.selfosUI.module('import-center').open()")
            page.locator('#import-center-sources').filter(has_text='garden-conversations').wait_for()
            print('Import dialog style:', page.locator('#import-center-dialog').evaluate("el => ({panel: getComputedStyle(el).getPropertyValue('--panel'), background: getComputedStyle(el).backgroundColor})"), flush=True)
            capture(page, '#import-center-dialog', output / 'import-center.png')
            write_inventory(output)
            browser.close()


if __name__ == '__main__':
    main()

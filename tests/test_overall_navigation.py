from html.parser import HTMLParser

from selfos.web.rendering.dashboard import generate_dashboard


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def test_overall_has_native_keyboard_navigation_to_life_page(tmp_path):
    vault = tmp_path / 'vault'
    vault.mkdir()
    html = generate_dashboard(vault).read_text(encoding='utf-8')
    elements = Elements(html).elements
    links = [attrs for tag, attrs in elements
             if tag == 'a' and 'knowledge-overall' in attrs.get('class', '').split()]
    assert len(links) == 1, 'Overall must be a native link, usable by keyboard'
    link = links[0]
    assert link['aria-labelledby'] == 'overall-title'
    assert link['href'] == '/life'
    targets = [(tag, attrs) for tag, attrs in elements if attrs.get('id') == 'dimension-cards']
    assert len(targets) == 1
    _, target = targets[0]
    assert 'grid' in target.get('class', '').split()
    assert 'data-selfos-life-panel' in target, 'Life data stays available on the dedicated page'

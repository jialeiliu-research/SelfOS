"""Demote known legacy dashboard controls without rebuilding user content."""
import re
from html.parser import HTMLParser

from selfos.web.rendering.resources import frontend_text
from selfos.web.rendering.life_scope import life_scope_changes

CONTEXT_ONLY = frozenset(('knowledge-btn', 'harvest-btn', 'staging-btn', 'knowledge-settings-entry',
                         'uploads-open', 'import-center-open', 'lang-toggle'))


def simplify_dashboard(page):
    # HTMLParser advances its line number only at LF, not at every separator
    # recognized by str.splitlines (for example CR or U+2028 inside scripts).
    offsets = [0] + [match.end() for match in re.finditer('\n', page)]
    changes = life_scope_changes(page, offsets, mark_default_grid=True, mark_life_panel=True)
    class Tags(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.footer = None
            self.style = None
        def position(self):
            line, column = self.getpos()
            return offsets[line - 1] + column
        def handle_starttag(self, tag, attributes):
            attrs = dict(attributes)
            raw = self.get_starttag_text()
            start = self.position()
            if attrs.get('id') in CONTEXT_ONLY and 'data-selfos-context-only' not in attrs:
                suffix = '/>' if raw.endswith('/>') else '>'
                extra = ' data-selfos-context-only' + ('' if 'hidden' in attrs else ' hidden')
                changes.append((start, start + len(raw), raw[:-len(suffix)] + extra + suffix))
            if tag == 'footer' and not attrs.get('id'):
                self.footer = start
            if tag == 'style' and attrs.get('id') == 'selfos-product-ui':
                self.style = start
        def handle_endtag(self, tag):
            end = self.position() + len('</' + tag + '>')
            if tag == 'footer' and self.footer is not None:
                fragment = page[self.footer:end]
                # Only the exact generated footer is owned here. Additional
                # user text, controls or scripts make this a custom footer.
                text = re.sub(r'<[^>]+>', '', fragment)
                owned = re.fullmatch(r'\s*SelfOS\s*[·Â]*\s*(?:Source|数据来源|来源):\s*vault/\s*[·Â]*\s*(?:View digest|查看原始摘要|查看原始概览)\s*', text)
                tags = re.findall(r'</?([a-zA-Z][a-zA-Z0-9-]*)\b', fragment)
                if owned and set(tags) <= {'footer', 'span', 'a'} and re.search(r'href=["\']vault/90_Inbox/["\']', fragment):
                    changes.append((self.footer, end, ''))
                self.footer = None
            if tag == 'style' and self.style is not None:
                changes.append((self.style, end, ''))
                self.style = None
    parser = Tags()
    parser.feed(page)
    # Replacing an owned container supersedes edits inside that container.
    changes = [change for change in changes if not any(
        (outer[0] < change[0] < outer[1] if change[0] == change[1]
         else outer[0] <= change[0] and change[1] <= outer[1]) and outer != change
        and outer[1] - outer[0] > change[1] - change[0] for outer in changes)]
    for start, end, replacement in sorted(changes, reverse=True):
        page = page[:start] + replacement + page[end:]
    style = '<style id="selfos-product-ui">' + frontend_text('styles/product-dashboard.css') + '</style>'
    from selfos.web.rendering.navigation import normalize_dialog_controls, life_presentation
    page=life_presentation(normalize_dialog_controls(page))
    if 'data-selfos-module="navigation"' not in page:
        script='<script data-selfos-module="navigation" data-selfos-generation="1">'+frontend_text('scripts/navigation.js')+'</script>'
        page=page.replace('</body>',script+'</body>',1)
    for owner in ('view-cache', 'page-navigation'):
        if 'data-selfos-module="'+owner+'"' not in page:
            script='<script data-selfos-module="'+owner+'" data-selfos-generation="1">'+frontend_text('scripts/'+owner+'.js')+'</script>'
            page=page.replace('</body>',script+'</body>',1)
    return page.replace('</head>', style + '</head>', 1)

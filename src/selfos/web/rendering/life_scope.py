"""Identify life-owned markup while preserving original customized HTML bytes."""
from html import escape,unescape
from html.parser import HTMLParser
from selfos.knowledge.scoring import SCORE_DIMENSIONS

_KEYS = frozenset(key for key, _, _ in SCORE_DIMENSIONS)
_VOID = frozenset(('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'))
_HEADING = '<h2 id="life-heading" class="product-life-heading" data-i18n="product.life">{}</h2>'
_ANCHOR = '<span id="dimension-cards" data-selfos-life-anchor tabindex="-1"></span>'


def life_scope_changes(page, offsets, *, mark_default_grid=False, mark_life_panel=False):
    """Return offset edits only for one explicit or unambiguous legacy grid."""
    from selfos.web.i18n import catalogs
    locales=catalogs()['locales']
    labels={locale['messages']['product.life'].strip() for locale in locales.values()}
    class Tags(HTMLParser):
        CDATA_CONTENT_ELEMENTS=('script','style','textarea','title')
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.stack=[];self.grids=[];self.headings=[];self.anchors=[];self.ids={}
        def position(self):
            line,column=self.getpos();return offsets[line-1]+column
        def handle_starttag(self,tag,attributes):
            attrs=dict(attributes);start=self.position();raw=self.get_starttag_text()
            inert=tag=='template' or 'inert' in attrs or any(frame['inert'] for frame in self.stack)
            if inert:attrs={};attributes=[]
            if attrs.get('id'):self.ids[attrs['id']]=self.ids.get(attrs['id'],0)+1
            for frame in self.stack:
                if frame['heading'] is not None:frame['heading']['child']=True
                if frame['anchor'] is not None:frame['anchor']['child']=True
            grid=None
            if tag=='div' and 'grid' in attrs.get('class','').split():
                grid=dict(start=start,raw=raw,attrs=attrs,cards=False);self.grids.append(grid)
            if tag=='div' and 'card' in attrs.get('class','').split() and attrs.get('data-key') in _KEYS:
                nearest=next((frame['grid'] for frame in reversed(self.stack) if frame['grid'] is not None),None)
                if nearest is not None:nearest['cards']=True
            heading=None
            if tag=='h2' and len(attributes)==3 and attrs==dict(id='life-heading',**{'class':'product-life-heading','data-i18n':'product.life'}):
                heading=dict(start=start,text=[],child=False)
            anchor=None
            if (tag=='span' and len(attributes)==3 and set(attrs)=={'id','data-selfos-life-anchor','tabindex'}
                    and attrs['id']=='dimension-cards' and attrs['tabindex']=='-1' and attrs['data-selfos-life-anchor'] in (None,'')):
                anchor=dict(text=[],child=False)
            if tag not in _VOID:self.stack.append(dict(tag=tag,start=start,grid=grid,heading=heading,anchor=anchor,inert=inert))
        def handle_comment(self,data):
            for frame in self.stack:
                if frame['heading'] is not None:frame['heading']['child']=True
                if frame['anchor'] is not None:frame['anchor']['child']=True
        def handle_data(self,data):
            for frame in self.stack:
                if frame['heading'] is not None:frame['heading']['text'].append(data)
                if frame['anchor'] is not None:frame['anchor']['text'].append(data)
        def handle_entityref(self,name):self.handle_data('&'+name+';')
        def handle_charref(self,name):self.handle_data('&#'+name+';')
        def handle_endtag(self,tag):
            index=next((index for index in range(len(self.stack)-1,-1,-1) if self.stack[index]['tag']==tag),None)
            if index is None:return
            frame=self.stack[index];del self.stack[index:]
            end=page.find('>',self.position())+1
            heading=frame['heading']
            if heading and not heading['child'] and unescape(''.join(heading['text'])).strip() in labels:
                self.headings.append((frame['start'],end))
            anchor=frame['anchor']
            if anchor and not anchor['child'] and not unescape(''.join(anchor['text'])).strip():self.anchors.append((frame['start'],end))
    parser=Tags();parser.feed(page)
    explicit=[grid for grid in parser.grids if grid['attrs'].get('id')=='dimension-cards']
    candidates=explicit or [grid for grid in parser.grids if grid['cards']]
    if len(candidates)!=1:return []
    grid=candidates[0];changes=[]
    # A customized reserved ID is not ours to remove or duplicate.
    foreign_target=parser.ids.get('dimension-cards',0)-len(parser.anchors)-len(explicit)
    if foreign_target:return []
    if mark_life_panel and 'data-selfos-life-panel' not in grid['attrs']:
        raw=grid['raw'];replacement=raw[:-1]+' data-selfos-life-panel'
        if mark_default_grid and not grid['attrs'].get('id'):
            replacement+=' id="dimension-cards" tabindex="-1"'
        changes.append((grid['start'],grid['start']+len(raw),replacement+'>'))
    def remove(start,end):
        if page[end:end+2]=='\r\n':end+=2
        elif page[end:end+1]=='\n':end+=1
        changes.append((start,end,''))
    for span in parser.headings+parser.anchors:remove(*span)
    prefix=''
    if not explicit:
        if mark_default_grid and not grid['attrs'].get('id') and not mark_life_panel:
            raw=grid['raw'];changes.append((grid['start'],grid['start']+len(raw),raw[:-1]+' id="dimension-cards" tabindex="-1">'))
        elif not (mark_life_panel and mark_default_grid and not grid['attrs'].get('id')):prefix=_ANCHOR+'\n'
    if parser.ids.get('life-heading',0)==len(parser.headings):
        heading=page[parser.headings[0][0]:parser.headings[0][1]] if parser.headings else _HEADING.format(escape(locales['en']['messages']['product.life']))
        prefix+=heading+'\n'
    if prefix:changes.append((grid['start'],grid['start'],prefix))
    return changes

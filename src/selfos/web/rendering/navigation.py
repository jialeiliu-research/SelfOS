"""Upgrade generated navigation controls without rewriting custom content."""
import re
from html import escape
from html.parser import HTMLParser

_CLOSE_KEYS = frozenset(('ui.model.close','auth.close','privacy.close','ui.import_settings.close',
    'search.close','center.close','onboarding.close','native.close','upload.close','changes.close'))
_VOID = frozenset(('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'))
_MODAL_ACTIONS={'harvest-modal':'jobs.close','staging-modal':'staging.close','dim-modal':'dimensions.close','progress-modal':'jobs.hide-progress'}
_DIALOGS=frozenset(('app-settings','model-settings','auth-change','privacy-settings','knowledge-settings','kb-detail','project-timeline','knowledge-changes','import-center-dialog','onboarding-dialog','native-dialog','uploads-dialog','schedule-settings'))


def navigation_markers(body, state):
    """Attach per-response identity outside the shared pure HTML cache."""
    markup=''.join('<meta name="selfos-navigation-'+name+'" content="'+escape(value,quote=True)+'">'
                   for name,value in (('session',state['session_scope']),('revision',state['data_revision'])))
    page=body.decode('utf-8')
    return re.sub(r'<head\b[^>]*>',lambda match:match[0]+markup,page,count=1,flags=re.I).encode('utf-8')


def normalize_dialog_controls(page):
    offsets=[0]+[match.end() for match in re.finditer('\n',page)]
    edits=[];dialogs=[]
    class Tags(HTMLParser):
        CDATA_CONTENT_ELEMENTS=('script','style','textarea','title')
        def __init__(self):super().__init__(convert_charrefs=False);self.stack=[]
        def position(self):
            line,column=self.getpos();return offsets[line-1]+column
        def handle_starttag(self,tag,attributes):
            attrs=dict(attributes);raw=self.get_starttag_text();start=self.position()
            inert=tag=='template' or 'inert' in attrs or any(frame['inert'] for frame in self.stack)
            dialog=None
            if tag=='dialog' and attrs.get('id') in _DIALOGS and not inert:
                dialog={'start':start+len(raw),'buttons':[]};dialogs.append(dialog)
            backdrop=attrs.get('id') if 'modal-backdrop' in attrs.get('class','').split() and not inert else None
            if tag=='div' and 'modal' in attrs.get('class','').split() and not inert:
                owner=next((frame['backdrop'] for frame in reversed(self.stack) if frame['backdrop']),None)
                if owner in _MODAL_ACTIONS:
                    dialog={'start':start+len(raw),'buttons':[],'action':_MODAL_ACTIONS[owner]};dialogs.append(dialog)
            key=attrs.get('data-i18n') or attrs.get('data-i18n-aria-label') or ('timeline.close' if attrs.get('id')=='pt-close' else None)
            parent=next((frame['dialog'] for frame in reversed(self.stack) if frame['dialog']),None)
            button=None
            if tag=='button' and parent and not inert and (key in _CLOSE_KEYS or attrs.get('id')=='pt-close'):
                button={'start':start,'attrs':attributes,'key':key};parent['buttons'].append(button)
            if tag not in _VOID:self.stack.append(dict(tag=tag,inert=inert,dialog=dialog,button=button,backdrop=backdrop))
        def handle_endtag(self,tag):
            index=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]['tag']==tag),None)
            if index is None:return
            frame=self.stack[index];del self.stack[index:]
            if frame['button']:frame['button']['end']=page.find('>',self.position())+1
    parser=Tags();parser.feed(page)
    for dialog in dialogs:
        buttons=[button for button in dialog['buttons'] if 'end' in button]
        if not buttons:
            if dialog.get('action'):
                markup='<button type="button" class="selfos-dismiss" data-selfos-action="'+dialog['action']+'" data-i18n-aria-label="ui.model.close" aria-label="Close">&times;</button>'
                edits.append((dialog['start'],dialog['start'],markup))
            continue
        button=buttons[0];attrs=dict(button['attrs']);key=button['key']
        attrs.pop('data-i18n',None)
        attrs['class']=' '.join(dict.fromkeys((attrs.get('class','')+' selfos-dismiss').split()))
        attrs['type']='button'
        if key:attrs['data-i18n-aria-label']=key
        attrs.setdefault('aria-label','Close')
        markup='<button'+''.join(' '+name if value is None else ' '+name+'="'+escape(value,quote=True)+'"' for name,value in attrs.items())+'>&times;</button>'
        for old in buttons:edits.append((old['start'],old['end'],''))
        edits.append((dialog['start'],dialog['start'],markup))
    for left,right,markup in sorted(edits,reverse=True):page=page[:left]+markup+page[right:]
    return page


def life_presentation(page, *, detail=False):
    """Mark only the canonical owned life grid; custom grids remain untouched."""
    offsets=[0]+[match.end() for match in re.finditer('\n',page)]
    edits=[];panels=[]
    class Tags(HTMLParser):
        CDATA_CONTENT_ELEMENTS=('script','style','textarea','title')
        def __init__(self):super().__init__(convert_charrefs=False);self.stack=[]
        def position(self):
            line,column=self.getpos();return offsets[line-1]+column
        def handle_starttag(self,tag,attributes):
            attrs=dict(attributes);start=self.position();raw=self.get_starttag_text()
            inert=tag=='template' or 'inert' in attrs or any(frame['inert'] for frame in self.stack)
            legacy_link=not inert and tag=='aside' and attrs.get('class')=='knowledge-overall'
            if not inert and tag in ('a','aside') and attrs.get('class')=='knowledge-overall':
                if legacy_link or attrs.get('href')!='/life':
                    attrs['href']='/life'
                    replacement='<a'+''.join(' '+name if value is None else ' '+name+'="'+escape(value,quote=True)+'"' for name,value in attrs.items())+'>'
                    edits.append((start,start+len(raw),replacement))
            panel=not inert and tag=='div' and 'data-selfos-life-panel' in attrs
            if tag not in _VOID:self.stack.append(dict(tag=tag,start=start,inert=inert,panel=panel,legacy_link=legacy_link))
        def handle_endtag(self,tag):
            index=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]['tag']==tag),None)
            if index is None:return
            frame=self.stack[index];del self.stack[index:]
            if frame['panel']:panels.append((frame['start'],page.find('>',self.position())+1))
            if frame['legacy_link']:edits.append((self.position(),page.find('>',self.position())+1,'</a>'))
    parser=Tags();parser.feed(page)
    content=''
    if detail and len(panels)==1:
        left,right=panels[0];content=page[left:right];edits.append((left,right,''))
    for left,right,replacement in sorted(edits,reverse=True):page=page[:left]+replacement+page[right:]
    if detail:
        title='<h1 class="selfos-life-title" data-i18n="product.life">Life overview</h1>'
        back='<a class="selfos-page-back" href="/" data-i18n-aria-label="onboarding.back" aria-label="Back">&#8592;</a>'
        page=re.sub(r'<body\b[^>]*>',lambda match:match[0][:-1]+' data-selfos-page="life">'+back+title+content,page,count=1)
    return page

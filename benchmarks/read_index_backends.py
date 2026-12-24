"""Experimental read backends. Never installed as product storage."""
import copy
import json
import sqlite3
from pathlib import Path
from selfos.app import library
from selfos.knowledge.search import search_terms,date_bound,match_fields

class MemoryBackend:
    def __init__(self,vault):self.vault=Path(vault)
    def query(self,**params):return library.list_knowledge(self.vault,**params)
    def close(self):pass

class FileBackend(MemoryBackend):
    def query(self,**params):
        # Only benchmark workers use this adapter: force the actual cold view path.
        with library._VIEW_LOCK:library._VIEWS.clear()
        return super().query(**params)

def fields_for(row,details):
    fields={name:' '.join(details[name]) for name in ('decisions','blockers','next_steps')}
    fields.update(title=row['title'],summary=row['summary'],evidence=details['evidence'],
        domain=row['domain'],project_context=' '.join(context['title'] for context in row['project_contexts'] if context['title_known']))
    return fields

class SQLiteBackend:
    def __init__(self,vault,index_path):
        from benchmarks.read_index_store import IndexStore
        self.store=IndexStore(vault,index_path,fields_for)
        self.vault,self.path=self.store.vault,self.store.path

    @property
    def last_update(self):return self.store.last_update

    def rebuild(self,*,cancel=lambda:False):return self.store.rebuild(cancel=cancel)

    def query(self,*,cancel=lambda:False,**params):
        from benchmarks.read_index_store import check,IndexChanged
        for attempt in range(3):
            check(cancel)
            try:
                with self.store.snapshot(cancel) as (connection,metadata):
                    return self._query(connection,metadata,cancel=cancel,**params)
            except IndexChanged:
                if attempt==2:raise
            except (sqlite3.Error,json.JSONDecodeError):
                check(cancel)
                if attempt==2:raise
                self.store.rebuild(cancel=cancel,repair=True)

    def _query(self,connection,metadata,category='all',query='',offset=0,limit=50,*,project='',source='',date_from='',date_to='',cancel=lambda:False):
        if not isinstance(category,str) or category not in ('all',*library.CATEGORIES):
            raise ValueError('Unknown knowledge category')
        terms=search_terms(query)
        if not isinstance(project,str) or len(project)>100:raise ValueError('Invalid project filter')
        if not isinstance(source,str) or len(source)>80:raise ValueError('Invalid source filter')
        date_from,date_to=date_bound(date_from),date_bound(date_to)
        if date_from and date_to and date_from>date_to:raise ValueError('Date range is reversed')
        if type(limit) is not int or not 1<=limit<=200:raise ValueError('Limit must be 1..200')
        if type(offset) is not int or offset<0:raise ValueError('Offset must be non-negative')
        where=' WHERE '+' AND '.join('instr(folded,?)>0' for _ in terms) if terms else ''
        rows=[];filtered_counts=dict.fromkeys(library.CATEGORIES,0)
        for (payload,) in connection.execute('SELECT payload FROM records'+where,terms):
            if cancel():raise ValueError('Read index query cancelled')
            row,details,_,_=json.loads(payload)
            if project and not any(context['id']==project for context in row['project_contexts']):continue
            if source and source not in row['source_types']:continue
            if date_from or date_to:
                try:observed=date_bound(row['date'][:10])
                except (ValueError,TypeError):continue
                if not observed or date_from and observed<date_from or date_to and observed>date_to:continue
            match=match_fields(fields_for(row,details),query,terms)
            if match is None:continue
            filtered_counts[row['category']]+=1
            if category=='all' or row['category']==category:rows.append({**row,**match})
        rows.sort(key=lambda row:(row['search_score'],row['date'],row['id']),reverse=True)
        return copy.deepcopy(dict(items=rows[offset:offset+limit],total=len(rows),offset=offset,limit=limit,
            counts=metadata['counts'],filtered_counts=filtered_counts,filters=metadata['filters']))

    def close(self):pass

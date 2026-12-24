"""Disposable SQLite snapshots with canonical version checks and recovery."""
import json
import hashlib
import os
import sqlite3
import tempfile
import threading
from collections import OrderedDict
from contextlib import contextmanager,closing
from datetime import datetime,timezone
from pathlib import Path
from selfos.app import library
from selfos.knowledge.preferences import preference_snapshot

class IndexChanged(ValueError):pass

_CLOCK_POLICIES=OrderedDict()
_CLOCK_LOCK=threading.RLock()

def check(cancel):
    if cancel():raise ValueError('Read index operation cancelled')

def temporal_state(vault,minute):
    # Correction replay itself activates preferences. Use the same minute floor
    # here, before classification, so an intra-minute transition is not lost.
    from selfos.storage.files import _read_json
    from selfos.storage.corrections import load_corrections
    from selfos.knowledge.corrections import apply_corrections
    return apply_corrections(_read_json(vault/'.knowledge_pipeline.json',{}),
        load_corrections(vault),as_of=minute)

def signature(vault):
    vault=Path(vault).resolve()
    values=[str(vault)]
    for name in ('.knowledge_pipeline.json','.knowledge_corrections.json','.knowledge_sources.json','.knowledge_settings.json'):
        path=vault/name
        if not path.resolve().is_relative_to(vault):raise ValueError('Canonical metadata escapes vault')
        stat=path.stat() if path.exists() else None
        values.append([name,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_ino] if stat else [name,None])
    content=json.dumps(values,separators=(',',':'))
    minute=datetime.now(timezone.utc).replace(second=0,microsecond=0)
    with _CLOCK_LOCK:
        if content not in _CLOCK_POLICIES:
            state=temporal_state(vault,minute)
            sensitive=any(record.get('scheduled') or record.get('has_future_support')
                for record in state.get('preferences',[]))
            temporal=dict(preferences=state.get('preferences',[]),records_history=[
                record for record in state.get('records_history',[])
                if record.get('original_category')=='preferences']) if sensitive else None
            _CLOCK_POLICIES[content]=dict(state=temporal,minute=None,fingerprint=None)
            for old in list(_CLOCK_POLICIES):
                if old!=content and json.loads(old)[0]==str(vault):del _CLOCK_POLICIES[old]
            while len(_CLOCK_POLICIES)>4:_CLOCK_POLICIES.popitem(last=False)
        _CLOCK_POLICIES.move_to_end(content)
        policy=_CLOCK_POLICIES[content]
        if policy['state'] is not None:
            # Match the library view's minute freshness. Exact-time replay could
            # pair a post-transition guard with a pre-transition cached view.
            if policy['minute']!=minute:
                snapshot=preference_snapshot(policy['state'],as_of=minute)
                payload=json.dumps(snapshot,sort_keys=True,ensure_ascii=False,separators=(',',':'))
                policy['fingerprint']=hashlib.sha256(payload.encode('utf-8')).hexdigest()
                policy['minute']=minute
        fingerprint=policy['fingerprint']
    # Only actual preference/history transitions invalidate unchanged content.
    values.append(fingerprint)
    return json.dumps(values,separators=(',',':'))

def connect(path):
    return sqlite3.connect(path,timeout=5,isolation_level=None)

class IndexStore:
    def __init__(self,vault,path,fields_for):
        self.vault=Path(vault).resolve();self.path=Path(path).resolve();self.fields_for=fields_for
        if self.path.is_relative_to(self.vault):raise ValueError('Disposable index must be outside canonical vault')
        self.path.parent.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock();self.last_update={}
        self.ensure()

    def load(self,cancel):
        check(cancel);version=signature(self.vault);records,counts=library._view(self.vault)
        projects={context['id']:context for row,_,_,_ in records for context in row['project_contexts']}
        metadata=dict(counts=counts,filters=dict(
            projects=sorted(projects.values(),key=lambda context:(context['title'],context['id'])),
            sources=sorted({kind for row,_,_,_ in records for kind in row['source_types']})))
        payloads={}
        for row,details,sources,original in records:
            check(cancel)
            payloads[row['id']]=(json.dumps((row,details,sources,original),ensure_ascii=False),
                '\n'.join(self.fields_for(row,details).values()).casefold())
        if signature(self.vault)!=version:raise IndexChanged('Canonical input changed during index build')
        return version,metadata,payloads

    @staticmethod
    def meta(connection):
        if connection.execute('PRAGMA user_version').fetchone()[0]!=2:raise sqlite3.DatabaseError('Unsupported index schema')
        row=connection.execute('SELECT version,payload FROM metadata WHERE id=1').fetchone()
        if row is None:raise sqlite3.DatabaseError('Missing index metadata')
        return row[0],json.loads(row[1])

    def ensure(self,cancel=lambda:False):
        check(cancel)
        try:
            with closing(connect(self.path)) as connection:
                version,_=self.meta(connection)
            if version==signature(self.vault):return
        except (sqlite3.Error,json.JSONDecodeError):
            self.rebuild(cancel=cancel,repair=True);return
        self.rebuild(cancel=cancel)

    def rebuild(self,*,cancel=lambda:False,repair=False):
        with self.lock:
            version,metadata,payloads=self.load(cancel);temporary=None
            if repair:
                fd,name=tempfile.mkstemp(prefix='selfos-index-',suffix='.sqlite',dir=self.path.parent)
                os.close(fd);temporary=Path(name);target=temporary
            else:target=self.path
            changed=0
            try:
                with closing(connect(target)) as connection:
                    # Set mode before publication, never while readers hold a live snapshot.
                    if repair:connection.execute('PRAGMA journal_mode=WAL')
                    connection.execute('BEGIN IMMEDIATE')
                    try:
                        connection.execute('CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY,payload TEXT NOT NULL,folded TEXT NOT NULL)')
                        connection.execute('CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY,version TEXT NOT NULL,payload TEXT NOT NULL)')
                        existing={identity:(payload,folded) for identity,payload,folded in connection.execute('SELECT id,payload,folded FROM records')}
                        for identity in existing.keys()-payloads.keys():
                            check(cancel);connection.execute('DELETE FROM records WHERE id=?',(identity,));changed+=1
                        for identity,value in payloads.items():
                            check(cancel)
                            if existing.get(identity)==value:continue
                            connection.execute('INSERT OR REPLACE INTO records VALUES (?,?,?)',(identity,*value));changed+=1
                        check(cancel)
                        if signature(self.vault)!=version:raise IndexChanged('Canonical input changed before index commit')
                        connection.execute('INSERT OR REPLACE INTO metadata VALUES (1,?,?)',(version,json.dumps(metadata)))
                        connection.execute('PRAGMA user_version=2');connection.execute('COMMIT')
                        wal=Path(str(target)+'-wal');wal_bytes=wal.stat().st_size if wal.exists() else 0
                    except BaseException:
                        connection.execute('ROLLBACK');raise
                if temporary is not None:
                    check(cancel)
                    if signature(self.vault)!=version:raise IndexChanged('Canonical input changed before index publication')
                    os.replace(temporary,self.path);temporary=None
                self.last_update=dict(mode='initial_atomic_publish' if repair else 'wal_transaction',
                    changed_rows=changed,records=len(payloads),wal_bytes=wal_bytes,version=version)
            finally:
                if temporary is not None:temporary.unlink(missing_ok=True)

    @contextmanager
    def snapshot(self,cancel):
        self.ensure(cancel)
        with closing(connect(self.path)) as connection:
            connection.set_progress_handler(lambda:1 if cancel() else 0,1000)
            connection.execute('BEGIN')
            try:
                version,metadata=self.meta(connection)
                if version!=signature(self.vault):raise IndexChanged('Canonical input changed before query')
                yield connection,metadata
                check(cancel)
                if version!=signature(self.vault):raise IndexChanged('Canonical input changed during query')
            finally:connection.execute('ROLLBACK')

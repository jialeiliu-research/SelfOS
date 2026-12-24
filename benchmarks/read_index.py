"""Synthetic exploratory read-index comparison; never reads a personal vault."""
import argparse
import json
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path


def timed(operation,repeats=7):
    values=[];result=None
    for _ in range(repeats):
        start=time.perf_counter();result=operation();values.append((time.perf_counter()-start)*1000)
    return result,round(statistics.median(values),3)


def benchmark(count):
    # Includes casefold expansion and CJK substring queries, not just ASCII tokens.
    rows=[{'id':i,'text':f'Project {i%97} decision source {i} '+('fitness preference' if i%31==0 else 'engineering research')+(' \u589e\u808c\u8ba1\u5212' if i%37==0 else '')+(' Stra\u00dfe' if i%41==0 else '')} for i in range(count)]
    queries=['fitness','project 17','\u589e\u808c','strasse','missing phrase']
    with tempfile.TemporaryDirectory(prefix='selfos-read-index-') as directory:
        root=Path(directory);canonical=root/'records.json';canonical.write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
        data,load_ms=timed(lambda:json.loads(canonical.read_text(encoding='utf-8')))
        cached,cache_build_ms=timed(lambda:[(row['id'],row['text'].casefold()) for row in data])
        connection=sqlite3.connect(root/'index.sqlite');connection.execute('CREATE TABLE records (id INTEGER PRIMARY KEY, folded TEXT NOT NULL)')
        start=time.perf_counter();connection.executemany('INSERT INTO records VALUES (?,?)',cached);connection.commit();build_ms=round((time.perf_counter()-start)*1000,3)
        output={'records':count,'canonical_bytes':canonical.stat().st_size,'sqlite_bytes':(root/'index.sqlite').stat().st_size,'json_load_ms':load_ms,'memory_fold_build_ms':cache_build_ms,'sqlite_build_ms':build_ms,'queries':{}}
        for query in queries:
            folded=query.casefold()
            baseline,baseline_ms=timed(lambda:[row['id'] for row in json.loads(canonical.read_text(encoding='utf-8')) if folded in row['text'].casefold()])
            memory,memory_ms=timed(lambda:[identity for identity,text in cached if folded in text])
            sql,sqlite_ms=timed(lambda:[row[0] for row in connection.execute('SELECT id FROM records WHERE instr(folded,?)>0 ORDER BY id',(folded,))])
            assert baseline==memory==sql,'Substring semantics changed'
            output['queries'][query]={'matches':len(sql),'json_reload_ms':baseline_ms,'memory_ms':memory_ms,'sqlite_scan_ms':sqlite_ms}
        connection.close()
        return output


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--records',type=int,nargs='+',default=[1000,10000,100000]);args=parser.parse_args()
    if any(not 1<=count<=1000000 for count in args.records):parser.error('Use 1..1000000 records')
    print(json.dumps([benchmark(count) for count in args.records],ensure_ascii=True,indent=2))

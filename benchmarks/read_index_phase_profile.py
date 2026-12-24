"""Sequential diagnostic phases on generated data; not a speedup benchmark."""
import argparse
import cProfile
import hashlib
import json
import platform
import pstats
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT))


def profile(count):
    from benchmarks.read_index_workload import make_workload
    from benchmarks.read_index_backends import SQLiteBackend
    from benchmarks import read_index_store as store
    from selfos.app import library
    from selfos.knowledge.corrections import create_action,record_version
    result=dict(records=count,phases={})
    def phase(name,operation):
        profiler=cProfile.Profile()
        start=time.perf_counter()
        value=profiler.runcall(operation)
        elapsed=(time.perf_counter()-start)*1000
        stats=pstats.Stats(profiler)
        rows=sorted(stats.stats.items(),key=lambda item:item[1][3],reverse=True)[:12]
        result['phases'][name]=dict(profiled_ms=round(elapsed,3),top_cumulative=[
            dict(file=Path(key[0]).name,line=key[1],function=key[2],
                 calls=data[1],self_seconds=round(data[2],6),cumulative_seconds=round(data[3],6))
            for key,data in rows])
        print(json.dumps(dict(event='phase',records=count,name=name,profiled_ms=round(elapsed,3))),flush=True)
        return value
    with tempfile.TemporaryDirectory(prefix='selfos-index-phases-') as scratch:
        root=Path(scratch)
        vault=phase('fixture',lambda:make_workload(root/'vault',count))
        phase('first_signature',lambda:store.signature(vault))
        phase('warm_signature',lambda:store.signature(vault))
        phase('canonical_view',lambda:library._view(vault))
        backend=phase('sqlite_build_with_warm_view',lambda:SQLiteBackend(vault,root/'index.sqlite'))
        try:
            response=phase('sqlite_query',lambda:backend.query(query='checkpoint'))
            expected=phase('memory_query',lambda:library.list_knowledge(vault,query='checkpoint'))
            if response!=expected:raise AssertionError('Complete response parity failed')
            state=library._state(vault)
            selected=state['preferences'][0]
            ledger=phase('create_correction',lambda:create_action(state,{},dict(
                action='edit',ids=[record_version('preferences',selected)],
                patch=dict(value='balanced',text='Synthetic corrected choice'))))
            (vault/'.knowledge_corrections.json').write_text(json.dumps(ledger),encoding='utf-8')
            phase('corrected_signature',lambda:store.signature(vault))
            corrected=phase('corrected_index_query',lambda:backend.query(query='Synthetic corrected choice'))
            if corrected!=library.list_knowledge(vault,query='Synthetic corrected choice'):
                raise AssertionError('Corrected response parity failed')
            result['parity']=True
        finally:backend.close()
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--records',type=int,nargs='+',default=[1000,10000])
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if any(not 4<=count<=10000 for count in args.records):
        parser.error('Diagnostic is bounded to 4..10000 records')
    report=dict(scope='Single sequential cProfile samples; profiler overhead included. Not paired speedup or full lifecycle/100k evidence.',
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        environment=dict(python=platform.python_version(),platform=sys.platform),
        source_sha256={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [Path(__file__),ROOT/'benchmarks/read_index_store.py',ROOT/'src/selfos/app/library.py',
                         ROOT/'src/selfos/knowledge/corrections.py']},results=[])
    for count in args.records:
        report['results'].append(profile(count))
        args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')

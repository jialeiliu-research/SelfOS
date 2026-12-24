"""Unprofiled paired identity/correction costs on generated data only."""
import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT))


def checksum(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def run(count,repeats,baseline):
    from benchmarks.read_index_workload import make_workload
    from selfos.knowledge import corrections,identity
    namespace={}
    exec(subprocess.check_output(['git','show',baseline+':src/selfos/knowledge/identity.py'],cwd=ROOT,text=True),namespace)
    old,new=namespace['record_version'],identity.record_version
    samples=[]
    with tempfile.TemporaryDirectory(prefix='selfos-identity-synthetic-') as scratch:
        vault=make_workload(Path(scratch)/'vault',count)
        state=json.loads((vault/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
        before=checksum(state)
        entries=list(corrections._entries(state))
        request=dict(action='edit',ids=[new('preferences',state['preferences'][0])],
            patch=dict(value='balanced',text='Synthetic corrected choice'))
        try:
            for index in range(repeats+1):
                pair={}
                for mode in (['baseline','optimized'] if index%2==0 else ['optimized','baseline']):
                    function=old if mode=='baseline' else new
                    start=time.perf_counter()
                    ids=[function(category,record) for category,record in entries]
                    identity_ms=(time.perf_counter()-start)*1000
                    corrections.record_version=function
                    start=time.perf_counter();ledger=corrections.create_action(state,{},request)
                    correction_ms=(time.perf_counter()-start)*1000
                    # Nonces/timestamps are generated independently by each call.
                    for action in ledger['actions']:
                        action.pop('id');action.pop('at')
                    pair[mode]=dict(identity_ms=identity_ms,correction_ms=correction_ms,
                        identities_sha256=checksum(ids),ledger_sha256=checksum(ledger))
                if pair['baseline']['identities_sha256']!=pair['optimized']['identities_sha256']:
                    raise AssertionError('Record identity parity failed')
                if pair['baseline']['ledger_sha256']!=pair['optimized']['ledger_sha256']:
                    raise AssertionError('Correction ledger parity failed')
                if checksum(state)!=before:raise AssertionError('Canonical input mutated')
                if index:samples.append(pair)
                print(json.dumps(dict(event='pair',records=count,index=index,excluded_warmup=index==0)),flush=True)
        finally:corrections.record_version=new
        medians={mode:{metric:round(statistics.median(pair[mode][metric] for pair in samples),3)
                      for metric in ['identity_ms','correction_ms']} for mode in ['baseline','optimized']}
        return dict(records=count,project_count=len(state['cards']),identities=len(entries),
            parity=True,input_unchanged=True,medians=medians,samples=samples)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--records',nargs='+',type=int,default=[1000,10000])
    parser.add_argument('--repeats',type=int,default=7)
    parser.add_argument('--baseline',default='b5f15aabc7e26bde070e10d42b2f32b355e1c1be')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not 3<=args.repeats<=15 or any(not 4<=n<=10000 for n in args.records):
        parser.error('Use 3..15 repeats and 4..10000 generated records')
    report=dict(scope='Sequential unprofiled alternating pairs, one excluded warmup per size. Identity and create_action costs only; not HTTP, task end-to-end or page speed.',
        baseline=args.baseline,commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        environment=dict(python=platform.python_version(),platform=platform.platform()),
        source_sha256={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [Path(__file__),ROOT/'src/selfos/knowledge/identity.py',ROOT/'src/selfos/knowledge/scopes.py',
                         ROOT/'src/selfos/knowledge/corrections.py',ROOT/'benchmarks/read_index_workload.py']},results=[])
    for count in args.records:
        report['results'].append(run(count,args.repeats,args.baseline))
        args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')

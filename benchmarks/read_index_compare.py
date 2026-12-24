"""Bounded subprocess comparison, with explicit startup and timeout reporting."""
import argparse
import json
import math
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT))
BACKENDS=('FileBackend','MemoryBackend','SQLiteBackend')

def validate_request(count,repeats):
    if type(count) is not int or not 1<=count<=1000000:raise ValueError('Use 1..1000000 synthetic records')
    if type(repeats) is not int or not 1<=repeats<=100:raise ValueError('Use 1..100 repetitions')

def run_worker(backend,count,repeats,*,timeout=1200):
    validate_request(count,repeats)
    if backend not in BACKENDS:raise ValueError('Unknown benchmark backend')
    if not isinstance(timeout,(int,float)) or isinstance(timeout,bool) or not math.isfinite(timeout) or not 0<timeout<=3600:raise ValueError('Use a worker timeout of 0..3600 seconds')
    request=dict(backend=backend,records=count,repeats=repeats)
    start=time.perf_counter()
    process=subprocess.Popen([sys.executable,'-u',str(ROOT/'benchmarks/read_index_worker.py'),
        '--request',json.dumps(request)],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        text=True,encoding='utf-8')
    ready=queue.Queue()
    threading.Thread(target=lambda:ready.put(process.stdout.readline()),daemon=True).start()
    try:
        line=ready.get(timeout=min(timeout,30))
        if not line or json.loads(line).get('event')!='ready':raise RuntimeError('Worker failed before ready')
        startup_ms=(time.perf_counter()-start)*1000
        output,error=process.communicate('go\n',timeout=max(.001,timeout-(time.perf_counter()-start)))
        if process.returncode:raise RuntimeError('Measurement worker failed: '+error[-4000:])
        report=json.loads(output);report['startup_ms']=round(startup_ms,3);return report
    except BaseException as error:
        if process.poll() is None:process.kill()
        process.communicate()
        if isinstance(error,(queue.Empty,subprocess.TimeoutExpired)):
            raise TimeoutError('Synthetic measurement worker exceeded its deadline') from error
        raise

def main():
    from selfos.storage.files import _atomic_write
    parser=argparse.ArgumentParser();parser.add_argument('--records',type=int,nargs='+',default=[1000,10000,100000])
    parser.add_argument('--repeats',type=int,default=7);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--timeout',type=float,default=1200);args=parser.parse_args()
    for count in args.records:validate_request(count,args.repeats)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    reports=[]
    for count in args.records:
        for backend in BACKENDS:
            print(f'Measuring {backend}: {count} records',flush=True)
            reports.append(run_worker(backend,count,args.repeats,timeout=args.timeout))
            # Persist completed workers so an interrupted long run loses no evidence.
            args.output.parent.mkdir(parents=True,exist_ok=True)
            _atomic_write(args.output,json.dumps(dict(schema=1,commit=commit,complete=False,runs=reports),indent=2).encode('utf-8'))
    for count in args.records:
        selected=[report for report in reports if report['records']==count]
        for query in selected[0]['queries']:
            if len({report['queries'][query]['response_sha256'] for report in selected})!=1:
                raise AssertionError('Cross-backend response parity failed')
    _atomic_write(args.output,json.dumps(dict(schema=1,commit=commit,complete=True,runs=reports),indent=2).encode('utf-8'))
    print('Completed equivalent synthetic measurement',flush=True)

if __name__=='__main__':main()

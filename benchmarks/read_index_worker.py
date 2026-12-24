"""Isolated measurement worker; all data is generated, never imported."""
import argparse
import hashlib
import json
import math
import os
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT))
QUERIES=('','增肌','strasse','checkpoint','missing phrase')

def summarize(values):
    if not values:raise ValueError('No timing samples')
    ordered=sorted(values)
    return dict(median_ms=round(statistics.median(ordered),3),
        p95_ms=round(ordered[math.ceil(.95*len(ordered))-1],3),samples=len(ordered))

def normalize_resource_rss(value,platform_name):
    return int(value) if platform_name=='darwin' else int(value)*1024

def peak_rss():
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD)]+[(name,ctypes.c_size_t)
                for name in ('peak_working','working','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile')]
        counters=Counters();counters.cb=ctypes.sizeof(counters)
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GetCurrentProcess.restype=wintypes.HANDLE
        api=ctypes.WinDLL('psapi',use_last_error=True).GetProcessMemoryInfo
        api.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD];api.restype=wintypes.BOOL
        if not api(kernel.GetCurrentProcess(),ctypes.byref(counters),counters.cb):raise ctypes.WinError(ctypes.get_last_error())
        return int(counters.peak_working),'Windows PeakWorkingSetSize bytes'
    import resource
    return normalize_resource_rss(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,sys.platform),'getrusage ru_maxrss '+('bytes' if sys.platform=='darwin' else 'KiB')

def fingerprint(response):
    return hashlib.sha256(json.dumps(response,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()

def verify_response(expected,actual):
    if expected!=actual:raise AssertionError('Search response parity failed')

def measure(request):
    from benchmarks.read_index_compare import validate_request,BACKENDS
    from benchmarks.read_index_workload import make_workload
    from benchmarks import read_index_backends
    from benchmarks.read_index_scenarios import update_scenario,lifecycle_scenarios
    from selfos.app.library import list_knowledge
    count,repeats=request['records'],request['repeats'];validate_request(count,repeats)
    name=request['backend']
    if name not in BACKENDS:raise ValueError('Unknown benchmark backend')
    root=Path(tempfile.mkdtemp(prefix='selfos-index-measure-'))
    fixture_start=time.perf_counter();vault=make_workload(root/'vault',count)
    fixture_ms=(time.perf_counter()-fixture_start)*1000
    factory=getattr(read_index_backends,name);start=time.perf_counter()
    backend=factory(vault,root/'index.sqlite') if name=='SQLiteBackend' else factory(vault)
    setup_ms=(time.perf_counter()-start)*1000;queries={};first_ms=None
    try:
        for query in QUERIES:
            start=time.perf_counter();initial=backend.query(query=query)
            cold_ms=(time.perf_counter()-start)*1000
            if first_ms is None:first_ms=cold_ms
            values=[];hashes=[fingerprint(initial)]
            for _ in range(repeats):
                start=time.perf_counter();response=backend.query(query=query)
                elapsed=(time.perf_counter()-start)*1000
                values.append(elapsed);hashes.append(fingerprint(response))
            if len(set(hashes))!=1:raise AssertionError('Repeated search response parity failed')
            queries[query]={**summarize(values),'first_request_ms':round(cold_ms,3),'response_sha256':hashes[0]}
        # Validation lies outside query timings; the public API is the authority.
        for query in QUERIES:
            if fingerprint(list_knowledge(vault,query=query))!=queries[query]['response_sha256']:
                raise AssertionError('Public library response parity failed')
        updates=update_scenario(vault,backend)
        lifecycle=lifecycle_scenarios(vault,backend)
        rss,rss_source=peak_rss();index_bytes=backend.path.stat().st_size if name=='SQLiteBackend' else 0
        return dict(records=count,backend=name,repeats=repeats,fixture_ms=round(fixture_ms,3),
            setup_ms=round(setup_ms,3),first_query_ms=round(first_ms,3),queries=queries,parity=True,
            peak_rss_bytes=rss,rss_source=rss_source,canonical_bytes=(vault/'.knowledge_pipeline.json').stat().st_size,
            index_bytes=index_bytes,updates=updates,lifecycle=lifecycle,scratch_name=root.name,
            environment=dict(python=platform.python_version(),platform=sys.platform,machine=platform.machine(),
                sqlite=sqlite3.sqlite_version,cpu_count=os.cpu_count()),
            timing_boundaries='Process ready/import, generated fixture, backend setup, first query; OS caches are not flushed. Hash validation is untimed. Peak RSS includes setup and updates.')
    finally:backend.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--request',required=True);args=parser.parse_args()
    request=json.loads(args.request)
    # Include benchmark/product imports in the parent's ready/startup boundary.
    from benchmarks import read_index_backends,read_index_workload,read_index_scenarios,read_index_compare
    print(json.dumps({'event':'ready'}),flush=True)
    if sys.stdin.readline().strip()!='go':raise ValueError('Missing worker start signal')
    print(json.dumps(measure(request),ensure_ascii=True),flush=True)

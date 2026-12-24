"""Paired browser measurements of the shared summary request owner."""
import json
import argparse
import hashlib
import platform
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import re
import math
import statistics
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT))
from benchmarks.read_index_workload import make_workload
from tests.http_helpers import serve_in_thread
from selfos.web import server as runtime
from selfos.web.rendering.dashboard import generate_dashboard
from selfos.security.auth import AuthManager
from selfos.sources.selection import save_sources
from selfos.sources import opencode_discovery
from selfos.web.rendering import dashboard_response as responses
from selfos.web.rendering.navigation import life_presentation
from selfos.storage.settings import load_settings
from selfos.knowledge.scoring import SCORE_DIMENSIONS
from selfos.web.rendering.resources import frontend_text


def stop_browser(process,node,endpoint,temporary):
    try:
        close=temporary/'close.json'
        close.write_text(json.dumps(dict(endpoint=endpoint,close=True)),encoding='utf-8')
        subprocess.run([node,str(ROOT/'benchmarks/shared_summary_browser.cjs'),str(close)],capture_output=True,timeout=10)
    except (subprocess.TimeoutExpired,OSError):pass
    if os.name=='nt':
        profile=str(temporary/'chrome').replace("'","''")
        command="Get-CimInstance Win32_Process -Filter \"Name = 'chrome.exe'\" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('"+profile+"') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        try:subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',command],capture_output=True,timeout=20)
        except (subprocess.TimeoutExpired,OSError):pass
    try:process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name=='nt':
            try:subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,timeout=10)
            except (subprocess.TimeoutExpired,OSError):pass
        if process.poll() is None:process.kill()
        process.wait(timeout=10)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--repeats',type=int,default=7)
    args=parser.parse_args()
    if not 1<=args.repeats<=30:parser.error('Use 1..30 measured pairs')
    chrome=Path(os.environ.get('SELFOS_CHROME','C:/Program Files/Google/Chrome/Application/chrome.exe'))
    node=shutil.which('node')
    if not chrome.is_file() or not node:
        raise RuntimeError('Existing Chromium and Node are required; nothing is installed')
    with tempfile.TemporaryDirectory(prefix='selfos-shared-summary-synthetic-',ignore_cleanup_errors=True) as directory:
        temporary=Path(directory)
        runtime.ROOT=temporary/'app';runtime.VAULT=runtime.ROOT/'vault'
        runtime.VAULT.mkdir(parents=True)
        make_workload(runtime.VAULT,1000)
        settings=load_settings(runtime.VAULT)
        for index in range(5):
            checkpoint=runtime.VAULT/'.knowledge_rebuild'/f'{index:024x}'/'.knowledge_pipeline.json'
            checkpoint.parent.mkdir(parents=True)
            cache={str(index*77+n):'fingerprint' for n in range(77)}
            checkpoint.write_text(json.dumps(dict(policy=settings,cache=cache,summaries={key:dict(text='Generated checkpoint summary '*50) for key in cache})),encoding='utf-8')
        source_root=temporary/'synthetic-conversations';source_root.mkdir()
        source_file=source_root/'session.jsonl';source_file.write_text('',encoding='utf-8')
        canonical=runtime.VAULT/'.knowledge_pipeline.json'
        state=json.loads(canonical.read_text(encoding='utf-8'))
        for source in state['sources'].values():source['path']=str(source_file)
        canonical.write_text(json.dumps(state,ensure_ascii=False,sort_keys=True),encoding='utf-8')
        save_sources(runtime.VAULT,{'roots':[str(source_root)],'exclusions':[]})
        opencode_discovery.discover_opencode=lambda:[]
        runtime.DASHBOARD=generate_dashboard(runtime.VAULT,{key:7 for key,_,_ in SCORE_DIMENSIONS})
        class QuietHandler(runtime.Handler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),QuietHandler)
        server.auth=AuthManager(runtime.ROOT,runtime.VAULT,directory=temporary/'private')
        password='Synthetic summary benchmark password only'
        server.auth.setup(password);token=server.auth.login(password)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        endpoint='http://127.0.0.1:'+str(port)
        config=temporary/'config.json';output=temporary/'output.json'
        config.write_text(json.dumps(dict(endpoint=endpoint,origin='http://127.0.0.1:'+str(server.server_port),token=token,output=str(output))),encoding='utf-8')
        original=responses.dashboard_response
        baseline_ref='286e800fcb7b2358af9734fe53146f14a0b54993'
        previous=subprocess.check_output(['git','show',baseline_ref+':src/selfos/resources/web/scripts/ui-request.js'],cwd=ROOT).decode('utf-8')
        current=frontend_text('scripts/ui-request.js')
        def baseline_response(source,*,detail=False):
            if detail:return life_presentation(baseline_response(source).decode('utf-8'),detail=True).encode('utf-8')
            page=original(source,detail=False).decode('utf-8')
            if page.count(current)!=1:raise AssertionError('Expected exactly one request owner')
            return page.replace(current,previous,1).encode('utf-8')
        samples={'baseline':[],'optimized':[]}
        report=dict(incomplete=True,records=1000,checkpoints=385,repeats=args.repeats,samples=samples,platform=platform.platform(),python=platform.python_version(),baseline_ref=baseline_ref,commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT/'src/selfos/resources/web/scripts').glob('*.js')},harness_hashes={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT/'benchmarks/shared_summary_browser.py',ROOT/'benchmarks/shared_summary_browser.cjs')},input_sha256=hashlib.sha256(canonical.read_bytes()).hexdigest(),scope='Same authenticated backend and generated vault. Only the request owner changes: baseline from 286e800, optimized shared in-flight summary transport. No lazy-loading or navigation PRs silently included. Fresh isolated browser context per sequence. One excluded warmup pair, alternating measured order, with no local tests/builds overlap. Visible two-frame readiness is a proxy, separate from knowledge freshness and all requests; real document paint is recorded separately. Source access is limited to the temporary empty synthetic file. No personal conversations or paid models.')
        def save():
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        process=subprocess.Popen([str(chrome),'--headless=new','--disable-gpu','--no-proxy-server','--no-first-run',f'--remote-debugging-port={port}',f'--user-data-dir={temporary / "chrome"}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        try:
            opener=build_opener(ProxyHandler({}))
            for _ in range(100):
                try:
                    with opener.open(endpoint+'/json/version',timeout=1) as response:
                        report['browser']=json.load(response)['Browser']
                    break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Synthetic browser did not start')
            with serve_in_thread(server):
                save()
                for repeat in range(args.repeats+1):
                    pair={}
                    for mode in (('baseline','optimized') if repeat%2==0 else ('optimized','baseline')):
                        responses.clear_cache();responses.dashboard_response=baseline_response if mode=='baseline' else original
                        config.write_text(json.dumps(dict(endpoint=endpoint,origin='http://127.0.0.1:'+str(server.server_port),token=token,output=str(output),mode=mode)),encoding='utf-8')
                        result=subprocess.run([node,str(ROOT/'benchmarks/shared_summary_browser.cjs'),str(config)],capture_output=True,text=True,timeout=90)
                        if result.returncode:raise RuntimeError(result.stdout+result.stderr)
                        sample=json.loads(output.read_text(encoding='utf-8'));pair[mode]=sample
                        if repeat:samples[mode].append(sample)
                        save();print(mode,repeat,{key:round(sample[key]['fresh_ready_ms'],1) for key in ('home','life','back')},flush=True)
                    for route in ('home','life','back'):
                        if pair['baseline'][route]['snapshot']!=pair['optimized'][route]['snapshot']:raise AssertionError('Paired displayed-data mismatch: '+route)
                report['results']={}
                for mode,rows in samples.items():
                    report['results'][mode]={}
                    for route in ('home','life','back'):
                        report['results'][mode][route]={}
                        for metric in ('restore_two_frame_ms','knowledge_ready_ms','fresh_ready_ms','fetch_count','summary_count'):
                            values=sorted(row[route][metric] for row in rows)
                            report['results'][mode][route][metric]=dict(median=statistics.median(values),p95=values[math.ceil(.95*len(values))-1])
                report['incomplete']=False;save()
        except Exception as error:
            report['error']=str(error);save();raise
        finally:
            responses.dashboard_response=original;responses.clear_cache()
            stop_browser(process,node,endpoint,temporary)


if __name__=='__main__':main()

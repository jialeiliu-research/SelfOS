"""Native navigation acceptance against a temporary generated vault only."""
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
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT))
from benchmarks.dashboard_browser_compare import stop_browser
from benchmarks.read_index_workload import make_workload
from tests.http_helpers import serve_in_thread
from selfos.web import server as runtime
from selfos.web.rendering.dashboard import generate_dashboard
from selfos.security.auth import AuthManager
from selfos.sources.selection import save_sources
from selfos.sources import opencode_discovery


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    chrome=Path(os.environ.get('SELFOS_CHROME','C:/Program Files/Google/Chrome/Application/chrome.exe'))
    node=shutil.which('node')
    if not chrome.is_file() or not node:
        raise RuntimeError('Existing Chromium and Node are required; nothing is installed')
    with tempfile.TemporaryDirectory(prefix='selfos-navigation-synthetic-',ignore_cleanup_errors=True) as directory:
        temporary=Path(directory)
        runtime.ROOT=temporary/'app';runtime.VAULT=runtime.ROOT/'vault'
        runtime.VAULT.mkdir(parents=True)
        make_workload(runtime.VAULT,1000)
        save_sources(runtime.VAULT,{'roots':[],'exclusions':[]})
        opencode_discovery.discover_opencode=lambda:[]
        runtime.DASHBOARD=generate_dashboard(runtime.VAULT)
        class QuietHandler(runtime.Handler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),QuietHandler)
        server.auth=AuthManager(runtime.ROOT,runtime.VAULT,directory=temporary/'private')
        password='Synthetic navigation password only'
        server.auth.setup(password);token=server.auth.login(password)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        endpoint='http://127.0.0.1:'+str(port)
        config=temporary/'config.json';output=temporary/'output.json'
        config.write_text(json.dumps(dict(endpoint=endpoint,origin='http://127.0.0.1:'+str(server.server_port),token=token,output=str(output))),encoding='utf-8')
        process=subprocess.Popen([str(chrome),'--headless=new','--disable-gpu','--no-proxy-server','--no-first-run',f'--remote-debugging-port={port}',f'--user-data-dir={temporary / "chrome"}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        try:
            opener=build_opener(ProxyHandler({}))
            for _ in range(100):
                try:
                    with opener.open(endpoint+'/json/version',timeout=1):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Synthetic browser did not start')
            with serve_in_thread(server):
                result=subprocess.run([node,str(ROOT/'benchmarks/navigation_restore_smoke.cjs'),str(config)],capture_output=True,text=True,timeout=90)
                if result.returncode:raise RuntimeError(result.stdout+result.stderr)
                report=json.loads(output.read_text(encoding='utf-8'))
                report.update(records=1000,platform=platform.platform(),python=platform.python_version(),source_hashes={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT/'src/selfos/resources/web/scripts').glob('*.js')},scope='Authenticated native Chromium behavior acceptance using a generated temporary vault. No personal conversations, model calls or persistent browser profile. Not a paired performance timing benchmark.')
                if args.output:
                    args.output.parent.mkdir(parents=True,exist_ok=True)
                    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
                print(json.dumps(dict(records=1000,displayed=len(report['restored']['records']),scroll=report['restored']['scroll'],same_document=report['initial']['timeOrigin']==report['restored']['timeOrigin'],http_errors=report['httpErrors'])))
        finally:
            stop_browser(process,node,endpoint,temporary)


if __name__=='__main__':main()

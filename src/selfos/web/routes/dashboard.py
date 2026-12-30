"""Dashboard HTTP routes; no server imports."""
import json
import tempfile
import uuid
import re
from pathlib import Path

class DashboardRoutes:
    def do_GET(self):
        if not self._local_request():return self._send_json(403,{'error':'Use the local SelfOS dashboard'})
        from selfos.web.react_ui import serve_react
        if serve_react(self):return
        if not self._auth_guard():return
        if self.path == '/__life_overview__':
            from selfos.knowledge.scoring import load_scores, SCORE_DIMENSIONS
            score_file = (self.runtime.VAULT / 'SCORES.md').resolve()
            if not score_file.is_relative_to(self.runtime.VAULT.resolve()) or (score_file.exists() and score_file.stat().st_size > 4 * 1024 * 1024):
                return self._send_json(400, {'code': 'scores_unavailable'})
            try:
                history = load_scores(self.runtime.VAULT)[:200]
                latest = history[0] if history else {}
                return self._send_json(200, {'history': history, 'dimensions': [
                    {'key': key, 'score': latest.get(key) if type(latest.get(key)) is int else None, 'date': latest.get('date')}
                    for key, _, _ in SCORE_DIMENSIONS if latest.get(key) != 'skip']})
            except (OSError, ValueError):
                return self._send_json(503, {'code': 'scores_unavailable'})
        if self.path=='/__navigation_state__':
            from selfos.app.navigation_state import navigation_state
            try:
                return self._send_json(200,navigation_state(self.runtime.ROOT,self.runtime.VAULT,self.runtime.DASHBOARD,self._token()))
            except (OSError,ValueError,TypeError):
                return self._send_json(503,{'code':'navigation_unavailable'})
        if self.path=='/__knowledge_schedule__': return self._schedule_get()
        from urllib.parse import urlparse,parse_qs
        parsed_path=urlparse(self.path)
        if parsed_path.path=='/__knowledge_relationships__':return self._relationships_get(parsed_path)
        if parsed_path.path == '/__knowledge_preview_estimate__':
            origin = self.headers.get('Origin')
            if (origin and origin != 'http://' + self.headers.get('Host', '')) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
                return self._send_json(403, {'code': 'estimate_forbidden'})
            from selfos.app.preview_estimates import refresh_preview_estimate
            try:
                if len(parsed_path.query) > 1024:
                    raise ValueError('Invalid estimate query')
                qs = parse_qs(parsed_path.query, keep_blank_values=True, strict_parsing=True)
                if set(qs) != {'kind', 'id'} or any(len(values) != 1 for values in qs.values()):
                    raise ValueError('Invalid estimate query')
                kind, identity = qs['kind'][0], qs['id'][0]
                if kind not in ('local', 'upload', 'native') or not re.fullmatch(r'[a-f0-9]{32}', identity):
                    raise ValueError('Invalid preview identity')
                return self._send_json(200, refresh_preview_estimate(self.runtime.VAULT, kind, identity))
            except (ValueError, TypeError, KeyError):
                return self._send_json(400, {'code': 'estimate_invalid'})
            except (OSError, RuntimeError):
                return self._send_json(503, {'code': 'estimate_unavailable'})
        if parsed_path.path in ('/__knowledge_qa_context__', '/__knowledge_qa_citation__'):
            from selfos.app.knowledge_qa import question_context, validate_citation, KnowledgeQAError
            try:
                if len(parsed_path.query) > 1024:
                    raise ValueError('Invalid citation query')
                qs = parse_qs(parsed_path.query)
                result = question_context(self.runtime.VAULT) if parsed_path.path == '/__knowledge_qa_context__' else validate_citation(
                    self.runtime.VAULT, qs.get('record', [''])[0], qs.get('revision', [''])[0])
                return self._send_json(200, result)
            except KnowledgeQAError as error:
                return self._send_json(409, {'code': error.code})
            except (ValueError, TypeError, KeyError):
                return self._send_json(400, {'code': 'qa_invalid'})
            except (OSError, RuntimeError):
                return self._send_json(503, {'code': 'qa_unavailable'})
        if parsed_path.path == '/__import_center__':
            origin = self.headers.get('Origin')
            if (origin and origin != 'http://' + self.headers.get('Host', '')) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
                return self._send_json(403, {'code': 'import_center_forbidden'})
            from selfos.app.import_center import import_center_status
            qs = parse_qs(parsed_path.query)
            try:
                result = import_center_status(self.runtime.VAULT, self.runtime.ROOT,
                    run=self.runtime.knowledge_run_status(),
                    offset=int(qs.get('offset', ['0'])[0]), limit=int(qs.get('limit', ['50'])[0]))
            except (ValueError, OSError):
                return self._send_json(400, {'code': 'import_center_unavailable'})
            return self._send_json(200, result)
        if parsed_path.path in ('/__knowledge_changes__','/__knowledge_change__','/__knowledge_change_source__','/__knowledge_record_changes__'):
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if (origin and origin!=f'http://{host}') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                return self._send_json(403,{'code':'history_forbidden'})
            from selfos.app.changes import list_changes,change_detail,change_source,record_change
            from selfos.storage.change_cursors import NavigationLimit
            qs=parse_qs(parsed_path.query)
            def value(key,default=''):return qs.get(key,[default])[0]
            try:
                session=self._token()
                if parsed_path.path=='/__knowledge_changes__':
                    result=list_changes(self.runtime.VAULT,session=session,cursor=value('cursor') or None,
                        category=value('category','all'),action=value('action','all'),conflict=value('conflict')=='true')
                elif parsed_path.path=='/__knowledge_record_changes__':
                    result=record_change(self.runtime.VAULT,value('record'),session=session,cursor=value('cursor') or None)
                elif parsed_path.path=='/__knowledge_change__':
                    result=change_detail(self.runtime.VAULT,value('id'),session=session,cursor=value('cursor') or None)
                else:
                    result=change_source(self.runtime.VAULT,value('id'),value('source'),session=session,proof=value('cursor') or None,
                        offset=int(value('offset','0')),limit=int(value('limit','24000')))
                return self._send_json(200,result)
            except NavigationLimit:return self._send_json(409,{'status':'history_navigation_limit'})
            except FileNotFoundError:return self._send_json(404,{'status':'missing'})
            except ValueError as error:return self._send_json(400,{'status':getattr(error,'code','invalid_metadata')})
            except (TypeError,KeyError):return self._send_json(400,{'status':'invalid_metadata'})
            except (OSError,RuntimeError):return self._send_json(503,{'status':'history_unavailable'})
        if parsed_path.path == '/__knowledge_uploads__':
            return self._upload_list()
        if parsed_path.path == '/__knowledge_upload_source__':
            return self._upload_source()
        if parsed_path.path == '/__knowledge_usage__':
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if (origin and origin!=f'http://{host}') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                return self._send_json(403, {'code':'usage_forbidden'})
            try:
                from selfos.app.workload import usage_status
                return self._send_json(200, usage_status(self.runtime.VAULT, self.runtime.ROOT))
            except (ValueError, TypeError, OSError, RuntimeError):
                return self._send_json(503, {'code':'usage_unavailable'})
        if parsed_path.path == '/__privacy__':
            from selfos.app.privacy import privacy_status
            try: return self._send_json(200,privacy_status(self.runtime.VAULT,self.runtime.ROOT))
            except (ValueError,OSError): return self._send_json(503,{'code':'privacy_unavailable'})
        if parsed_path.path == '/__knowledge_quality__':
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if (origin and origin!=f'http://{host}') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                return self._send_json(403, {'code':'quality_forbidden'})
            from selfos.app.quality_report import quality_report
            try:return self._send_json(200, quality_report(self.runtime.VAULT))
            except (ValueError,OSError,TypeError,AttributeError,KeyError):
                return self._send_json(503, {'code':'quality_unavailable'})
        if parsed_path.path == '/__onboarding__':
            try:
                from selfos.app.onboarding import onboarding_status
                return self._send_json(200, onboarding_status(self.runtime.VAULT, self.runtime.ROOT))
            except (ValueError, OSError, TypeError):
                return self._send_json(503, {'code': 'onboarding_unavailable'})
        if parsed_path.path=='/__knowledge_corrections__':
            from selfos.app.corrections import correction_metadata
            try:return self._send_json(200,correction_metadata(self.runtime.VAULT))
            except (ValueError,OSError):return self._send_json(503,{'code':'correction_unavailable'})
        if parsed_path.path == '/__knowledge_run__':
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if (origin and origin!=f'http://{host}') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                return self._send_json(403,{'error':'Use the local SelfOS dashboard'})
            return self._send_json(200, self.runtime.knowledge_run_status())
        if parsed_path.path in ('/__knowledge__','/__knowledge_item__','/__knowledge_source__','/__knowledge_timeline__'):
            origin=self.headers.get('Origin');host=self.headers.get('Host','')
            if (origin and origin!=f'http://{host}') or self.headers.get('Sec-Fetch-Site')=='cross-site':
                return self._send_json(403,{'error':'Knowledge is available from the local dashboard only'})
            from selfos.app.library import list_knowledge, knowledge_detail, knowledge_source, knowledge_timeline
            qs=parse_qs(parsed_path.query)
            try:
                if parsed_path.path=='/__knowledge_timeline__':
                    result=knowledge_timeline(self.runtime.VAULT,qs.get('id',[''])[0],
                        category=qs.get('category',['all'])[0],offset=int(qs.get('offset',['0'])[0]),
                        limit=int(qs.get('limit',['50'])[0]),revision=qs.get('revision',[''])[0])
                elif parsed_path.path=='/__knowledge__':
                    result=list_knowledge(self.runtime.VAULT,category=qs.get('category',['all'])[0],query=qs.get('query',[''])[0],
                        offset=int(qs.get('offset',['0'])[0]),limit=int(qs.get('limit',['50'])[0]),
                        project=qs.get('project',[''])[0],source=qs.get('source',[''])[0],
                        date_from=qs.get('date_from',[''])[0],date_to=qs.get('date_to',[''])[0])
                elif parsed_path.path=='/__knowledge_item__':
                    qa_revision=qs.get('qa_revision',[''])[0]
                    if qa_revision:
                        from selfos.app.knowledge_qa import validate_citation
                        validate_citation(self.runtime.VAULT,qs.get('id',[''])[0],qa_revision)
                    result=knowledge_detail(self.runtime.VAULT,qs.get('id',[''])[0],
                        source_offset=int(qs.get('source_offset',['0'])[0]))
                    if qa_revision:validate_citation(self.runtime.VAULT,qs.get('id',[''])[0],qa_revision)
                else:
                    qa_revision=qs.get('qa_revision',[''])[0]
                    if qa_revision:
                        from selfos.app.knowledge_qa import validate_citation
                        validate_citation(self.runtime.VAULT,qs.get('qa_record',[''])[0],qa_revision,qs.get('id',[''])[0])
                    result=knowledge_source(self.runtime.VAULT,qs.get('id',[''])[0],
                        offset=int(qs.get('offset',['0'])[0]),limit=int(qs.get('limit',['24000'])[0]))
                    if qa_revision:validate_citation(self.runtime.VAULT,qs.get('qa_record',[''])[0],qa_revision,qs.get('id',[''])[0])
                return self._send_json(200,result)
            except KeyError as error:return self._send_json(404,{'error':str(error).strip("'"),'code':'not_found'})
            except (ValueError,TypeError) as error:return self._send_json(400,{'error':str(error),
                'code':getattr(error,'code','invalid_search' if parsed_path.path=='/__knowledge__' else 'invalid_source_request')})
        if self.path == '/__knowledge_summary__':
            from selfos.app.knowledge_status import get_summary
            try:
                return self._send_json(200, get_summary(self.runtime.VAULT))
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                return self._send_json(503, {'code': 'summary_unavailable'})
        if self.path == '/__knowledge_settings__':
            from selfos.app.knowledge import get_status
            return self._send_json(200, get_status(self.runtime.VAULT))
        if self.path == '/__model_settings__':
            from selfos.providers.settings import public_config
            return self._send_json(200, public_config(self.runtime.ROOT))
        if self.path in ("/", "/dashboard.html", "/life", "/legacy", "/react"):
            if self.runtime.DASHBOARD.exists():
                body = self.runtime.DASHBOARD.read_bytes()
                from selfos.web.rendering.dashboard_response import dashboard_response
                body=dashboard_response(body, detail=self.path == '/life')
                if self.path == '/legacy':
                    body=body.replace(b'<body>', b'<body><a href="/" style="display:block;padding:16px;text-align:center">SelfOS Home / &#36820;&#22238;&#39318;&#39029; &rarr;</a>', 1)
                from selfos.app.navigation_state import navigation_state
                from selfos.web.rendering.navigation import navigation_markers
                try:
                    body=navigation_markers(body,navigation_state(self.runtime.ROOT,self.runtime.VAULT,self.runtime.DASHBOARD,self._token()))
                except (OSError,ValueError,TypeError):
                    pass  # Without markers, retain ordinary authenticated navigation.
                self._send(200, body, "text/html; charset=utf-8")
            else:
                self._send_json(404, {"error": "dashboard.html not found — run python -m selfos harvest first"})
        elif self.path == "/__staging__":
            staging_dir = self.runtime.VAULT / "91_Staging"
            files = []
            if staging_dir.exists():
                for f in sorted(staging_dir.glob("*.md")):
                    text = f.read_text(encoding="utf-8", errors="replace")
                    # parse frontmatter target
                    target = ""
                    for line in text.splitlines():
                        if line.startswith("target:"):
                            target = line.split(":", 1)[1].strip()
                            break
                    files.append({
                        "name": f.name,
                        "target": target,
                        "content": text,
                    })
            self._send_json(200, {"files": files})
        elif self.path.startswith(("/__harvest_stream__", "/__knowledge_stream__")):
            # SSE endpoint: stream harvest.py stdout line by line
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(self.path)
            knowledge = parsed.path == "/__knowledge_stream__"
            if parsed.path not in ("/__knowledge_stream__", "/__harvest_stream__"):
                return self._send_json(404, {"error": "not found"})
            if knowledge:
                origin = self.headers.get("Origin")
                host = self.headers.get("Host", "")
                if (origin and origin != f"http://{host}") or self.headers.get("Sec-Fetch-Site") == "cross-site":
                    return self._send_json(403, {"error": "Knowledge import must be started from the local SelfOS dashboard"})
            qs = parse_qs(parsed.query, keep_blank_values=True)
            full = qs.get("full", ["0"])[0] == "1"
            from selfos.app.jobs import command, child_environment
            cmd = command('knowledge' if knowledge else 'harvest', self.runtime.ROOT)
            if knowledge:
                cmd.extend(['--vault', str(self.runtime.VAULT)])
                if sum(key in qs for key in ('preview', 'upload_preview', 'native_preview')) > 1:
                    return self._send_json(400, {'code':'preview_selection_invalid'})
                if 'native_preview' in qs:
                    try:
                        if len(qs['native_preview']) != 1 or 'action' in qs:
                            raise ValueError('Invalid native preview request')
                        from selfos.app.harness_imports import resolve_native
                        native = resolve_native(self.runtime.VAULT, qs['native_preview'][0])
                        if not native['sessions']:
                            raise ValueError('No pending native work')
                        cmd.extend(['--native-preview', native['id']])
                    except (ValueError, TypeError, KeyError, OSError):
                        return self._send_json(400, {'code':'native_preview_invalid'})
                if 'upload_preview' in qs:
                    try:
                        if len(qs['upload_preview']) != 1 or 'preview' in qs or 'action' in qs:
                            raise ValueError('Invalid document preview request')
                        from selfos.app.upload_preview import resolve_upload_preview
                        document_preview = resolve_upload_preview(self.runtime.VAULT, qs['upload_preview'][0])
                        if not document_preview['sessions']:
                            raise ValueError('Document preview has no pending work')
                        cmd.extend(['--upload-preview', document_preview['id']])
                    except (ValueError, OSError, TypeError, KeyError):
                        return self._send_json(400, {'code': 'upload_preview_invalid'})
                if 'preview' in qs:
                    try:
                        if len(qs['preview']) != 1 or qs.get('action', [''])[0] == 'rebuild':
                            raise ValueError('Invalid preview request')
                        from selfos.app.onboarding import resolve_preview, _progress
                        preview = resolve_preview(self.runtime.VAULT, qs['preview'][0])
                        if _progress(self.runtime.VAULT)['preview_id'] != preview['id'] or not preview['sessions']:
                            raise ValueError('Preview is not current or has no work')
                        cmd.extend(['--onboarding-preview', preview['id']])
                    except (ValueError, OSError, TypeError, KeyError):
                        return self._send_json(400, {'code': 'onboarding_invalid'})
            if full and not knowledge:
                cmd.append("--full")
            stop_file = None
            if knowledge:
                if qs.get('action', [''])[0] == 'rebuild':
                    cmd.append('--rebuild')
                from selfos.app.jobs import reserve_job, attach_job, finish_job
                owner = reserve_job(self.runtime.KNOWLEDGE_RUN, self.runtime.KNOWLEDGE_RUN_LOCK, origin='manual')
                if owner is None:
                    return self._send_json(409, {"error": "Knowledge import already running"})
                stop_file = owner['stop_file']
                cmd.extend(["--stop-file", str(stop_file)])
            proc = None
            outcome = None
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                proc = self.runtime.subprocess.Popen(
                    cmd, stdout=self.runtime.subprocess.PIPE, stderr=self.runtime.subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", cwd=str(self.runtime.ROOT),
                    bufsize=1, env=child_environment()
                )
                if knowledge:
                    attach_job(self.runtime.KNOWLEDGE_RUN, self.runtime.KNOWLEDGE_RUN_LOCK, owner['job_id'], proc)
                for line in self.runtime._process_lines(proc, self.runtime._knowledge_run_line if knowledge else None):
                    if not self._session_alive():raise ConnectionAbortedError('Login session expired. Sign in again to resume.')
                    if line is None:
                        self.wfile.write(b': heartbeat\n\n')
                        self.wfile.flush()
                    else:
                        data = json.dumps({"line": line.rstrip("\n")})
                        self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                        self.wfile.flush()
                ok = proc.returncode == 0
                outcome = {'done': True, 'ok': ok, 'cancelled': bool(stop_file and stop_file.exists())}
                self.wfile.write(f"data: {json.dumps(outcome)}\n\n".encode("utf-8"))
                self.wfile.flush()
            except Exception as e:
                try:
                    self.wfile.write(f"data: {json.dumps({'done': True, 'ok': False, 'error': str(e)})}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except Exception:
                    pass
            finally:
                if stop_file is not None:
                    cancelled = stop_file.exists()
                    if proc is not None and proc.poll() is None:
                        # Let the child finish its current request and atomic save.
                        stop_file.touch()
                        cancelled = True
                        proc.wait()
                    reader = getattr(proc, '_selfos_output_reader', None)
                    if reader is not None: reader.join()
                    if outcome is None:
                        outcome = {'done': True, 'ok': bool(proc is not None and proc.returncode == 0),
                                   'cancelled': cancelled}
                    finish_job(self.runtime.KNOWLEDGE_RUN, self.runtime.KNOWLEDGE_RUN_LOCK, owner['job_id'], outcome)
                    stop_file.unlink(missing_ok=True)
        else:
            self._send_json(404, {"error": "not found"})

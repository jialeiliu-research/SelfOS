"""Application-local opt-in scheduling; no browser connection owns these jobs."""
import threading
import time

from selfos.app import jobs
from selfos.app.schedule_sources import ScheduleSources
from selfos.knowledge.schedule_policy import decision, validate_config
from selfos.sources.selection import load_sources, source_entries
from selfos.storage.schedule import load_schedule, save_schedule


class Scheduler:
    def __init__(self, runtime, *, clock=time.time):
        self.runtime=runtime; self.clock=clock; self.sources=ScheduleSources(runtime.VAULT)
        self.lock=threading.RLock(); self.shutdown=threading.Event(); self.thread=None; self.owner=None

    def __enter__(self): return self
    def __exit__(self,*args): self.stop()

    def configure(self, value):
        with self.lock:
            config=validate_config(value,source_entries(load_sources(self.runtime.VAULT)))
            current=load_schedule(self.runtime.VAULT)
            state={**current['state'],'next_run':self.clock()+config['interval_minutes']*60 if config['enabled'] else None}
            save_schedule(self.runtime.VAULT,config,state)
            return self.status()

    def status(self):
        with self.lock:
            value=load_schedule(self.runtime.VAULT)
            available=source_entries(load_sources(self.runtime.VAULT))
            config=validate_config(value['config'],available)
            return dict(config=config,state=value['state'],available=available,
                        job=jobs.knowledge_run_status(self.runtime.KNOWLEDGE_RUN,self.runtime.KNOWLEDGE_RUN_LOCK))

    def _result(self, status, now, owner=None, completed=0, *, expected_config=None, expected_deadline=None):
        runtime=self.runtime
        result=dict(status=status,finished_at=now,job_id=None if owner is None else owner['job_id'],completed=completed)
        with self.lock:
            current=load_schedule(runtime.VAULT)
            if (status=='indexing' and current['config']['enabled'] and current['config']==expected_config
                    and current['state']['next_run']==expected_deadline):
                current['state']['next_run']=min(current['state']['next_run'],now+1)
            save_schedule(runtime.VAULT,current['config'],{**current['state'],'last_result':result})
        return result

    def tick(self, *, now=None):
        now=self.clock() if now is None else now; runtime=self.runtime
        with self.lock:
            try: current=load_schedule(runtime.VAULT)
            except (ValueError,OSError): return dict(status='invalid')
            config,state=current['config'],current['state']
            action=decision(config,state,now,False)
            if action['action'] in ('disabled','invalid','not_due'):
                if action['action']=='disabled': self.sources.close()
                return dict(status=action['action'])
            owner=jobs.reserve_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,origin='schedule')
            if owner is None:
                save_schedule(runtime.VAULT,config,{**state,'next_run':now+60})
                return self._result('deferred',now)
            self.owner=owner
            try: save_schedule(runtime.VAULT,config,{**state,'next_run':action['next_run']})
            except (ValueError,OSError):
                jobs.finish_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,owner['job_id'],dict(ok=False,cancelled=False))
                self.owner=None
                return dict(status='invalid')
        marker=owner['stop_file']; process=None; status='failed'
        cancelled=lambda:marker.exists() or self.shutdown.is_set()
        try:
            work=self.sources.prepare(config,cancel=cancelled)
            for warning in work.get('warnings',[]):
                runtime._knowledge_run_line('Scheduled scan skipped source: '+warning['code'])
            status=work['status']
            if status=='ready' and not cancelled():
                cmd=jobs.command('knowledge',runtime.ROOT,'--vault',str(runtime.VAULT),
                    '--schedule-preview',work['id'],'--stop-file',str(marker),'--workers','1')
                process=runtime.subprocess.Popen(cmd,stdout=runtime.subprocess.PIPE,stderr=runtime.subprocess.STDOUT,
                    text=True,encoding='utf-8',errors='replace',cwd=str(runtime.ROOT),bufsize=1,env=jobs.child_environment(),**jobs.worker_options())
                jobs.attach_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,owner['job_id'],process)
                for _ in runtime._process_lines(process,runtime._knowledge_run_line):
                    if self.shutdown.is_set(): marker.touch()
                status='stopped' if cancelled() else 'completed' if process.returncode==0 else 'failed'
            elif cancelled(): status='stopped'
        except Exception:
            status='stopped' if cancelled() else 'failed'
        finally:
            if process is not None and process.poll() is None:
                marker.touch(); process.wait(); status='stopped'
            reader=getattr(process,'_selfos_output_reader',None)
            if reader is not None: reader.join()
            outcome=dict(done=True,ok=status in ('completed','empty','indexing'),cancelled=status=='stopped')
            with runtime.KNOWLEDGE_RUN_LOCK:
                completed=len(runtime.KNOWLEDGE_RUN.get('saved',set()))
            jobs.finish_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,owner['job_id'],outcome)
            marker.unlink(missing_ok=True)
            self.owner=None
        try: return self._result(status,max(now,self.clock()),owner,completed,
                                 expected_config=config,expected_deadline=action['next_run'])
        except (ValueError,OSError): return dict(status='invalid')

    def start(self):
        if self.thread is not None: return
        def run():
            try:
                while not self.shutdown.is_set():
                    try: self.tick()
                    except Exception: pass
                    self.shutdown.wait(1)
            finally: self.sources.close()
        self.thread=threading.Thread(target=run,name='selfos-schedule',daemon=True); self.thread.start()

    def stop(self):
        self.shutdown.set()
        owner=self.owner
        if owner is not None: owner['stop_file'].touch()
        if self.thread is not None: self.thread.join(timeout=1)
        else: self.sources.close()


def scheduler_for(runtime):
    scheduler=getattr(runtime,'SCHEDULER',None)
    if scheduler is None:
        scheduler=Scheduler(runtime); runtime.SCHEDULER=scheduler
    return scheduler

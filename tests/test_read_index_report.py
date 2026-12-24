"""Measurement reports must describe actual boundaries and fail on parity errors."""
import pytest

def test_nearest_rank_p95_and_median_are_explicit():
    from benchmarks.read_index_worker import summarize
    assert summarize([1,2,3,4,100])==dict(median_ms=3,p95_ms=100,samples=5)
    with pytest.raises(ValueError):summarize([])

@pytest.mark.parametrize('platform,value,expected',[('linux',1024,1048576),('darwin',1024,1024)])
def test_resource_peak_rss_units_are_normalized(platform,value,expected):
    from benchmarks.read_index_worker import normalize_resource_rss
    assert normalize_resource_rss(value,platform)==expected

def test_mismatched_search_response_is_a_measurement_failure():
    from benchmarks.read_index_worker import verify_response
    with pytest.raises(AssertionError,match='parity'):verify_response({'items':[1]},{'items':[2]})

@pytest.mark.parametrize('count,repeats',[(0,7),(1000001,7),(1000,0),(1000,101),(True,7)])
def test_invalid_measurement_bounds_are_rejected_before_spawning(count,repeats):
    from benchmarks.read_index_compare import validate_request
    with pytest.raises(ValueError):validate_request(count,repeats)

def test_isolated_worker_report_has_separate_setup_query_and_memory_metrics(tmp_path):
    from benchmarks.read_index_compare import run_worker
    report=run_worker('SQLiteBackend',40,2,timeout=60)
    assert report['records']==40 and report['backend']=='SQLiteBackend'
    assert report['startup_ms']>=0 and report['setup_ms']>=0 and report['first_query_ms']>=0
    assert report['peak_rss_bytes']>0 and report['rss_source']
    assert report['parity'] is True
    assert report['queries']['missing phrase']['samples']==2
    assert report['updates']['canonical_unchanged_by_index'] is True
    assert report['updates']['wal_bytes_at_commit']>=0
    assert report['updates']['mode']=='wal_transaction'
    assert report['lifecycle']['concurrency']['consistent'] is True
    assert report['lifecycle']['privacy']['excluded_source_denied'] is True
    assert report['lifecycle']['correction']['applied'] is True
    assert report['lifecycle']['recovery']['corruption_recovered'] is True

def test_unknown_backend_is_rejected():
    from benchmarks.read_index_compare import run_worker
    with pytest.raises(ValueError):run_worker('unknown',40,2)

def test_minimum_supported_workload_reports_inapplicable_correction(tmp_path):
    from benchmarks.read_index_compare import run_worker
    report=run_worker('FileBackend',1,1,timeout=60)
    assert report['records']==1 and report['parity'] is True
    assert report['lifecycle']['correction']['applicable'] is False

def test_scenario_publication_uses_product_sharing_retry(tmp_path,monkeypatch):
    import json
    from benchmarks.read_index_scenarios import publish
    from selfos.storage import files
    path=tmp_path/'canonical.json';path.write_text('old',encoding='utf-8')
    original=files.os.replace;attempts=0
    def sharing(source,target):
        nonlocal attempts
        attempts+=1
        if attempts<3:
            assert path.read_text(encoding='utf-8')=='old'
            error=PermissionError('Synthetic Windows sharing violation');error.winerror=5
            raise error
        return original(source,target)
    monkeypatch.setattr(files.os,'replace',sharing)
    publish(path,{'version':'new'})
    assert json.loads(path.read_text(encoding='utf-8'))=={'version':'new'}
    assert attempts==3

def test_worker_failure_is_not_reported_as_a_successful_measurement(tmp_path,monkeypatch):
    from benchmarks import read_index_compare as runner
    script=tmp_path/'benchmarks/read_index_worker.py';script.parent.mkdir()
    script.write_text('import json,sys\nprint(json.dumps({"event":"ready"}),flush=True)\nsys.stdin.readline()\nraise RuntimeError("Synthetic worker failure")\n'.replace('\\n','\n'),encoding='utf-8')
    monkeypatch.setattr(runner,'ROOT',tmp_path)
    with pytest.raises(RuntimeError,match='Synthetic worker failure'):runner.run_worker('FileBackend',40,2,timeout=10)

def test_worker_deadline_terminates_only_its_own_synthetic_process(tmp_path,monkeypatch):
    from benchmarks import read_index_compare as runner
    script=tmp_path/'benchmarks/read_index_worker.py';script.parent.mkdir()
    script.write_text('import json,sys,time\nprint(json.dumps({"event":"ready"}),flush=True)\nsys.stdin.readline()\nwhile True: time.sleep(1)\n'.replace('\\n','\n'),encoding='utf-8')
    monkeypatch.setattr(runner,'ROOT',tmp_path)
    with pytest.raises(TimeoutError):runner.run_worker('FileBackend',40,2,timeout=1)

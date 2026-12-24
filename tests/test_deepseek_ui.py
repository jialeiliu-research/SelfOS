from selfos.web.rendering.resources import frontend_text
from selfos.web.i18n import catalogs
from tests.test_deepseek_directory import fixture
from selfos.sources.selection import save_sources


def test_native_source_picker_exposes_typed_directory_and_localized_labels():
    page=frontend_text('templates/onboarding.html')
    assert 'id="native-kind"' in page
    assert 'value="deepseek_directory"' in page
    assert 'id="native-diagnostics"' in page
    script=frontend_text('scripts/opencode.js')
    assert 'deepseek_directory' in script
    assert 'preview?.diagnostics' in script
    for locale in ('en','zh-CN'):
        messages=catalogs()['locales'][locale]['messages']
        for key in ('native.deepseek_directory','native.opencode_database','native.kind',
                    'native.unsupported_format','schedule.deepseek_directory'):
            assert key in messages


def test_onboarding_availability_reports_selected_native_directory_without_reading_logs(tmp_path,monkeypatch):
    from selfos.app.onboarding import onboarding_status
    root,_,selection=fixture(tmp_path,1)
    vault=tmp_path/'vault';save_sources(vault,selection)
    def unexpected(*a,**kw):
        raise AssertionError('Availability must not scan conversations')
    monkeypatch.setattr('selfos.sources.deepseek_logs.read_log',unexpected)
    status=onboarding_status(vault,tmp_path)
    entry=next(item for item in status['availability'] if item['kind']=='deepseek_directory')
    assert entry['source']=='deepseek' and entry['available']

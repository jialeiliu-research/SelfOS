'''Typed native source dispatch, independent of storage and classification.'''
def profile_for(entry):
    if entry.get('kind')=='opencode_database':
        from selfos.sources.opencode_records import PROFILE
        return PROFILE
    if entry.get('kind')=='deepseek_directory':
        from selfos.sources.deepseek_logs import PROFILE
        return PROFILE
    raise ValueError('Unsupported native source adapter')

def scan_native(entry,selection,*,database_scanner=None,**kwargs):
    if entry.get('kind')=='opencode_database':
        if database_scanner is None:
            from selfos.sources.opencode_database import scan_database
            database_scanner=scan_database
        return database_scanner(entry['path'],selection,**kwargs)
    if entry.get('kind')=='deepseek_directory':
        from selfos.sources.deepseek_directory import scan_directory
        return scan_directory(entry['path'],selection,**kwargs)
    raise ValueError('Unsupported native source adapter')

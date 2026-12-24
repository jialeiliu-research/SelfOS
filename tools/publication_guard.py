"""Scan staged files or complete Git history without printing sensitive values."""
import argparse,json,os,pathlib,re,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
PATTERNS=[rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{24,}']
PRIVATE_PARTS={'.runtime','memory','.claude','.codex','vault','artifacts','reports','test-results','node_modules'}
PRIVATE_SUFFIXES={'.pem','.key','.p12','.pfx','.db','.sqlite','.sqlite3','.png','.jpg','.jpeg','.pdf','.zip','.war','.log'}
def git(*args,root=ROOT):
    return subprocess.check_output(['git',*args],cwd=root)
def scan_file(name,data):
    problems=[];p=pathlib.PurePosixPath(name)
    if any(v in p.parts for v in PRIVATE_PARTS) or p.suffix.lower() in PRIVATE_SUFFIXES or (p.name.startswith('.env') and p.name!='.env.example'):
        problems.append((name,'private-or-binary-file'))
    if len(data)>2*1024*1024:problems.append((name,'oversized-file'))
    if b'\0' in data:problems.append((name,'binary-file'))
    if any(re.search(v,data) for v in PATTERNS):problems.append((name,'credential-pattern'))
    extra=json.loads(os.environ.get('PUBLICATION_FORBIDDEN_TEXT','[]'))
    if not isinstance(extra,list) or not all(isinstance(v,str) and v for v in extra):raise ValueError('Invalid scan policy')
    if any(v.lower().encode() in data.lower() for v in extra):problems.append((name,'private-policy-marker'))
    return problems
def scan_tree(ref,root=ROOT):
    problems=[]
    for entry in git('ls-tree','-r','-z',ref,root=root).split(b'\0'):
        if not entry:continue
        metadata,name=entry.split(b'\t',1);mode,kind,sha=metadata.split();name=name.decode('utf8')
        if kind!=b'blob' or mode not in (b'100644',b'100755'):
            problems.append((name,'unsupported-file-mode'));continue
        if int(git('cat-file','-s',sha.decode(),root=root))>2*1024*1024:
            problems.append((name,'oversized-file'));continue
        problems.extend(scan_file(name,git('cat-file','blob',sha.decode(),root=root)))
    return problems
def scan_history(ref='HEAD',root=ROOT):
    if git('rev-parse','--is-shallow-repository',root=root).strip()!=b'false':raise ValueError('Full history required')
    commits=git('rev-list',ref,root=root).decode().splitlines()
    if len(commits)>10000:raise ValueError('History review limit exceeded')
    problems=[];trees=set()
    for commit in commits:
        problems.extend(scan_file('commit-message',git('show','-s','--format=%B',commit,root=root)))
        tree=git('show','-s','--format=%T',commit,root=root).strip().decode()
        if tree not in trees:problems.extend(scan_tree(tree,root=root));trees.add(tree)
    return problems
def scan_staged(root=ROOT):
    problems=[]
    for name in git('diff','--cached','--name-only','--diff-filter=ACMR','-z',root=root).split(b'\0'):
        if name:problems.extend(scan_file(name.decode('utf8'),git('show',':'+name.decode('utf8'),root=root)))
    return problems
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--history',nargs='?',const='HEAD');parser.add_argument('--tree');args=parser.parse_args()
    try:
        problems=scan_history(args.history) if args.history else scan_tree(args.tree) if args.tree else scan_staged()
        for name,category in sorted(set(problems)):print(name+': '+category)
        if problems:return 1
        print('Publication safety check passed');return 0
    except Exception as error:
        print('Publication check failed: '+type(error).__name__,file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())

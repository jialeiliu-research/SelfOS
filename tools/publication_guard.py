"""Scan staged files or complete Git history without printing sensitive values."""
import argparse,hashlib,json,os,pathlib,re,struct,subprocess,sys,zlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
PATTERNS=[rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{24,}']
PRIVATE_PARTS={'.runtime','memory','.claude','.codex','vault','artifacts','reports','test-results','node_modules'}
PRIVATE_SUFFIXES={'.pem','.key','.p12','.pfx','.db','.sqlite','.sqlite3','.png','.jpg','.jpeg','.pdf','.zip','.war','.log'}
def git(*args,root=ROOT):
    return subprocess.check_output(['git',*args],cwd=root)
IMAGE_MANIFEST='docs/images/reviewed-images.json'
def image_manifest(data):
    if not data:return {}
    if len(data)>65536:raise ValueError('Image manifest too large')
    result=json.loads(data)
    if not isinstance(result,dict) or len(result)>32:raise ValueError('Invalid image manifest')
    if any(not re.fullmatch(r'docs/images/[A-Za-z0-9][A-Za-z0-9_.-]*\.png',name) or not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha) for name,sha in result.items()):raise ValueError('Invalid reviewed image entry')
    return result
def reviewed_png(name,data,images):
    if images.get(name)!=hashlib.sha256(data).hexdigest() or len(data)>2*1024*1024 or data[:8]!=b'\x89PNG\r\n\x1a\n':return False
    offset=8;chunks=[];compressed=[];expected=0
    while offset+12<=len(data):
        length=struct.unpack('>I',data[offset:offset+4])[0];kind=data[offset+4:offset+8];end=offset+12+length
        if end>len(data) or kind not in (b'IHDR',b'IDAT',b'IEND'):return False
        content=data[offset+8:offset+8+length];crc=struct.unpack('>I',data[offset+8+length:end])[0]
        if zlib.crc32(kind+content)&0xffffffff!=crc:return False
        if kind==b'IHDR':
            if chunks or length!=13:return False
            width,height=struct.unpack('>II',content[:8])
            if not 0<width<=3840 or not 0<height<=2160:return False
            if content[8]!=8 or content[9] not in (2,6) or content[10:]!=b'\0\0\0':return False
            stride=1+width*(3 if content[9]==2 else 4);expected=height*stride
        if kind==b'IDAT':compressed.append(content)
        chunks.append(kind);offset=end
        if kind==b'IEND':
            if length!=0 or offset!=len(data) or chunks[0]!=b'IHDR' or not compressed:return False
            try:
                decoder=zlib.decompressobj();pixels=decoder.decompress(b''.join(compressed),expected+1)
            except zlib.error:return False
            return len(pixels)==expected and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail and all(pixels[row*stride]<=4 for row in range(height))
    return False
def scan_file(name,data,images=None):
    if reviewed_png(name,data,images or {}):return []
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
    problems=[];entries=[]
    for entry in git('ls-tree','-r','-z',ref,root=root).split(b'\0'):
        if not entry:continue
        metadata,name=entry.split(b'\t',1);mode,kind,sha=metadata.split();name=name.decode('utf8')
        if kind!=b'blob' or mode not in (b'100644',b'100755'):
            problems.append((name,'unsupported-file-mode'));continue
        entries.append((name,sha.decode()))
    shas=list(dict.fromkeys(sha for _,sha in entries));blobs={}
    if shas:
        query=('\n'.join(shas)+'\n').encode()
        sizes=subprocess.check_output(['git','cat-file','--batch-check'],cwd=root,input=query).decode().splitlines()
        selected=[];total=0
        if len(sizes)!=len(shas):raise ValueError('Incomplete object metadata')
        for expected,line in zip(shas,sizes):
            sha,kind,size=line.split();size=int(size)
            if sha!=expected or kind!='blob' or size<0:raise ValueError('Invalid object metadata')
            if size<=2*1024*1024:selected.append((sha,size));total+=size
        if total>32*1024*1024:raise ValueError('Tree review memory limit exceeded')
        if selected:
            raw=subprocess.check_output(['git','cat-file','--batch'],cwd=root,input=('\n'.join(sha for sha,_ in selected)+'\n').encode());offset=0
            for expected,size in selected:
                end=raw.index(b'\n',offset);sha,kind,actual=raw[offset:end].decode().split();offset=end+1
                if sha!=expected or kind!='blob' or int(actual)!=size or raw[offset+size:offset+size+1]!=b'\n':raise ValueError('Object batch mismatch')
                blobs[sha]=raw[offset:offset+size];offset+=size+1
            if offset!=len(raw):raise ValueError('Unexpected object batch tail')
    manifest=next((blobs.get(sha) for name,sha in entries if name==IMAGE_MANIFEST),None);images=image_manifest(manifest)
    for name,sha in entries:
        if sha not in blobs:problems.append((name,'oversized-file'));continue
        problems.extend(scan_file(name,blobs[sha],images))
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
    result=subprocess.run(['git','show',':'+IMAGE_MANIFEST],cwd=root,capture_output=True)
    manifest=result.stdout if result.returncode==0 else None
    images=image_manifest(manifest)
    for name in git('diff','--cached','--name-only','--diff-filter=ACMR','-z',root=root).split(b'\0'):
        if name:problems.extend(scan_file(name.decode('utf8'),git('show',':'+name.decode('utf8'),root=root),images))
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

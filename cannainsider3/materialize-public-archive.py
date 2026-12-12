"""Export pinned Git blob bytes, bypassing checkout or archive substitutions."""
import hashlib,json,pathlib,re,subprocess,sys
from pathlib import PurePosixPath
repo,tree_file,out_dir,manifest_file,commit=sys.argv[1:]
out=pathlib.Path(out_dir);mf=pathlib.Path(manifest_file)
assert re.fullmatch(r'[0-9a-f]{40}',commit)
assert subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()==commit
raw=json.loads(pathlib.Path(tree_file).read_text(encoding='utf-8-sig'))
assert not raw.get('truncated')
expected=[x for x in raw['tree'] if x['type']=='blob']
assert len({x['path'] for x in expected})==len(expected)
assert all(x['mode'] in ('100644','100755') for x in expected)
assert not out.exists() and not mf.exists()
out.mkdir(parents=True)
seen={}; known={}
p=subprocess.Popen(['git','-C',repo,'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
try:
    for e in expected:
        name=e['path'];parts=PurePosixPath(name).parts
        assert parts and not any(x in ('.','..','.git') for x in parts) and not name.startswith('/') and '\\' not in name
        target=out.joinpath(*parts);target.parent.mkdir(parents=True,exist_ok=True)
        if e['sha'] in known:
            b=known[e['sha']].read_bytes()
        else:
            p.stdin.write((e['sha']+'\n').encode());p.stdin.flush()
            hdr=p.stdout.readline().decode().strip().split()
            assert hdr==[e['sha'],'blob',str(e['size'])],(name,hdr,e['size'])
            b=p.stdout.read(e['size']);assert p.stdout.read(1)==b'\n'
        assert len(b)==e['size'],name
        assert hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()==e['sha'],name
        target.write_bytes(b);known.setdefault(e['sha'],target)
        seen[name]={'path':name,'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'git_blob':e['sha']}
finally:
    p.stdin.close();p.stdout.close();assert p.wait()==0
assert len(seen)==len(expected)
entries=sorted(seen.values(),key=lambda x:x['path'])
manifest={'schema_version':1,'legacy_public_commit':commit,'files':entries}
mf.write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
print(json.dumps({'files':len(entries),'pdfs':sum(x['path'].endswith('.pdf') for x in entries),'bytes':sum(x['size'] for x in entries),'unique_blob_count':len(known),'manifest_sha256':hashlib.sha256(mf.read_bytes()).hexdigest()}))

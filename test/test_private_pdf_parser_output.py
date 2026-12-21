import importlib.util,sys,pathlib,tempfile,time,json,hashlib

def main():
    source=pathlib.Path(__file__).resolve().parents[1]/'ops/release-pipeline/private_pdf_preflight.py'
    spec=importlib.util.spec_from_file_location('candidate',source)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    results=[]
    def check(name,code,expect=None,**kw):
        start=time.monotonic()
        try:
            got=m.run_bounded([sys.executable,'-c',code],**kw)
            passed=expect is None and got[0]==0
        except Exception as e:
            passed=expect is not None and isinstance(e,expect)
        results.append({'case':name,'passed':passed,'elapsed_seconds':round(time.monotonic()-start,3)})
    check('normal','print("ok")')
    check('stdout_exact','import sys; sys.stdout.buffer.write(b"x"*1024)',stdout_limit=1024)
    check('stdout_over','import sys; sys.stdout.buffer.write(b"x"*1025)',ValueError,stdout_limit=1024)
    check('stderr_exact','import sys; sys.stderr.buffer.write(b"x"*1024)',stderr_limit=1024)
    check('stderr_over','import sys; sys.stderr.buffer.write(b"x"*1025)',ValueError,stderr_limit=1024)
    check('large_output','import sys; sys.stdout.buffer.write(b"x"*1000000)',ValueError,stdout_limit=1024)
    check('timeout','import time; time.sleep(2)',TimeoutError,timeout=0.15)
    check('dual_stream','import sys; sys.stdout.buffer.write(b"x"*1024); sys.stderr.buffer.write(b"x"*1024)',stdout_limit=1024,stderr_limit=1024)
    for name,tail,expected,kw in [('timeout_with_child','time.sleep(4)',TimeoutError,{'timeout':0.35}),('exited_parent_with_child','',TimeoutError,{'timeout':0.35}),('overflow_with_child','sys.stdout.buffer.write(b"x"*100000); sys.stdout.flush(); time.sleep(4)',ValueError,{'stdout_limit':1024})]:
        with tempfile.TemporaryDirectory() as td:
            marker=pathlib.Path(td)/'child-finished'
            child='import time,pathlib; time.sleep(1); pathlib.Path('+repr(str(marker))+').write_text("finished")'
            parent='import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",'+repr(child)+']); '+tail
            check(name,parent,expected,**kw)
            time.sleep(1.15)
            results[-1]['child_cleanup_passed']=not marker.exists()
            results[-1]['passed']=results[-1]['passed'] and results[-1]['child_cleanup_passed']
    report={'candidate_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'tests':results,'passed':sum(t['passed'] for t in results),'total':len(results),'development_only':True,'full_regression_revalidation_completed':False,'production_isolation_verified':False,'publication_authorized':False}
    print(json.dumps(report,indent=2));sys.exit(0 if report['passed']==report['total'] else 1)

if __name__ == "__main__":
    main()

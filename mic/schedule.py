import argparse,json,sqlite3,sys,time,threading,uuid,tempfile,subprocess,math
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from collections import Counter
import psutil
from . import recovery as rec
from .design.integrity import require
from .engine.runner import ROOT

def queue(db,plan):
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        row=c.execute("SELECT manifest FROM experiment_plans WHERE id=? AND integrity='PASS'",(plan,)).fetchone()
        require(row and json.loads(row[0])['schema']==3,'Sealed schema 3 required')
        m=json.loads(row[0]); tasks={}
        for j,s,f,n,state in c.execute('SELECT e.job,e.seed,p.factors,a.attempt,a.status FROM experiment_jobs e JOIN parameter_sets p ON p.id=e.parameters LEFT JOIN attempts a ON a.job=e.job AND a.attempt=(SELECT max(attempt) FROM attempts WHERE job=e.job) WHERE e.plan=? ORDER BY e.ordinal',(plan,)):
            require(j,'Missing job'); tasks.setdefault(j,(s,json.loads(f),n or 0,state or 'PENDING'))
        return m,tasks

def supervise(cmd,beat,stop,timeout):
    with tempfile.TemporaryFile() as out:
        p=psutil.Popen(cmd,cwd=ROOT,stdout=out,stderr=subprocess.STDOUT)
        start=time.monotonic(); due=start+30
        try:
            while p.poll() is None:
                now=time.monotonic()
                if stop.is_set() or now-start>=timeout: raise TimeoutError('Stopped; inspect before recovery')
                if now>=due: beat(); due=now+30
                stop.wait(.1)
            out.seek(0); line=out.readline().decode(errors='replace').strip()
            require(p.returncode==0,'Runner failed: '+line)
            return Path(line)
        finally:
            if p.poll() is None:
                try:
                    p.suspend(); children=p.children(recursive=True)
                    for child in reversed(children):
                        try: child.kill()
                        except psutil.NoSuchProcess: pass
                    psutil.wait_procs(children,timeout=5)
                finally:
                    if p.poll() is None: p.kill()
                    p.wait()

def execute(a,m,j,item,stop):
    seed,params,_,_=item; owner=uuid.uuid4().hex
    cmd=[sys.executable,'-m','mic','run','baseline','--config',m['baseline'],'--build-id',m['build_id'],'--profile',m['profile'],'--steps',str(m['steps']),'--seed',seed,'--timeout',str(a.timeout)]
    for k,v in params.items(): cmd.extend(['--set',k+'='+v])
    token=rec.run(a.db,'claim',j,owner)['token']
    def update(action): return rec.run(a.db,action,j,owner,token)
    update('start')
    d=supervise(cmd,lambda:update('heartbeat'),stop,a.timeout+30)
    update('heartbeat')
    require(d.resolve().parent==(ROOT/'runtime/runs/baseline').resolve() and d.name.startswith('run_'),'Unexpected run path')
    verdict=rec.check(d,m,params,seed)
    state='COMPLETED' if verdict=='VALIDATED' else 'INVALID'
    with closing(sqlite3.connect(a.db)) as c,c:
        c.execute('BEGIN IMMEDIATE'); now=int(time.time())
        require(c.execute("UPDATE attempts SET status=?,ended=?,expires=NULL,evidence=? WHERE job=? AND owner=? AND token=? AND status='RUNNING' AND expires>?",(state,now,str(d),j,owner,token,now)).rowcount==1,'Lease lost')
    return state

def dispatch(a):
    m,tasks=queue(a.db,a.plan)
    print(json.dumps(Counter(t[3] for t in tasks.values())))
    if not a.execute: return
    pending=iter([(j,t) for j,t in tasks.items() if t[3]=='PENDING' or (a.resume and t[3] in ('FAILED','INTERRUPTED') and t[2]<3)][:a.max_jobs])
    stop=threading.Event(); active={}; deadline=time.monotonic()+3600*a.hours; errors=0
    with ThreadPoolExecutor(a.workers) as pool:
        try:
            while True:
                while len(active)<a.workers and time.monotonic()<deadline:
                    pair=next(pending,None)
                    if not pair: break
                    require(psutil.virtual_memory().available>=a.ram*2**30 and psutil.disk_usage(str(ROOT)).free>=a.disk*2**30,'Resource floor reached')
                    j,t=pair; active[pool.submit(execute,a,m,j,t,stop)]=j
                if not active: break
                for f in wait(active,timeout=.5,return_when=FIRST_COMPLETED).done:
                    j=active.pop(f); result=f.result(); print(j,result,flush=True); errors+=result!='COMPLETED'
        except KeyboardInterrupt:
            stop.set(); raise
    require(not errors,'Invalid results')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',type=Path,required=True); p.add_argument('--plan',required=True)
    mode=p.add_mutually_exclusive_group()
    for k in ('execute','dry-run','status'): mode.add_argument('--'+k,action='store_true')
    p.add_argument('--resume',action='store_true')
    for k,n in [('workers',4),('timeout',1200),('max-jobs',100000),('hours',8.),('ram',4.),('disk',10.)]: p.add_argument('--'+k,type=type(n),default=n)
    a=p.parse_args()
    if not all(math.isfinite(x) and x>0 for x in (a.workers,a.timeout,a.max_jobs,a.hours,a.ram,a.disk)): p.error('Positive limits required')
    try: dispatch(a)
    except (ValueError,OSError,sqlite3.Error,psutil.Error) as e: p.error(str(e))

if __name__=='__main__': main()

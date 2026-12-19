import csv,json,os,statistics as st,subprocess,sys,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ..engine.runner import ROOT,select

def register(commands):
    p=commands.add_parser('benchmark')
    p.add_argument('model',choices=['baseline'])
    p.add_argument('--workers',type=int,nargs='+',default=[1,2,3,4])
    p.add_argument('--runs',type=int,default=4)
    p.add_argument('--steps',type=int,default=50)
    p.add_argument('--seed',type=int,default=1001)
    p.add_argument('--profile',choices=['macro','reference'],default='macro')
    p.add_argument('--set',action='append',default=[])
    p.add_argument('--build-id')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--confirm-ac',action='store_true',help='Confirm AC manually if battery status unavailable')

def choose(rates):
    return min(p for p,q in rates.items() if q>=.95*max(rates.values()))

def plan(a):
    w=a.workers
    if w!=sorted(set(w)) or w[0]!=1 or w[-1]>min(4,a.runs) or min(a.steps,a.seed)<1:
        raise ValueError('Use increasing workers starting at 1, up to min(4,runs), positive seed and steps')
    return list(range(a.seed,a.seed+a.runs))

def append(path,row):
    with path.open('a',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,row.keys())
        if not f.tell(): writer.writeheader()
        writer.writerow(row)

def run(a):
    import psutil
    seeds=plan(a)
    exe,digest=select(ROOT/'runtime/builds/baseline',a.build_id)
    build=exe.parents[1].name
    base=ROOT/'runtime/benchmarks/baseline'
    base.mkdir(parents=True,exist_ok=True)
    root=Path(tempfile.mkdtemp(dir=base,prefix='benchmark_'))
    print(root,flush=True)
    (root/'logs').mkdir()
    def save(name,obj):
        (root/name).write_text(json.dumps(obj,indent=2),encoding='utf8')
    meta=dict(args=vars(a),seeds=seeds,build=build,exe_sha256=digest,status='DRY_RUN' if a.dry_run else 'RUNNING')
    save('manifest.json',meta)
    print(meta,flush=True)
    if a.dry_run: return
    env=dict(os.environ,PYTHONIOENCODING='utf-8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    refs={}
    rates={}
    def job(seed):
        row=dict(workers=w,seed=seed,run_id='',completed=False,validated=False,match=None,seconds=0,rss=0,output_bytes=0,config='',sha256='',error='')
        try:
            power=psutil.sensors_battery()
            if not (power.power_plugged if power else a.confirm_ac): raise ValueError('AC required')
            if psutil.disk_usage(str(root)).free<50*2**30 or psutil.virtual_memory().available<4*2**30: raise ValueError('Resource reserve')
            cmd=[sys.executable,'-m','mic']
            opts=['run','baseline','--build-id',build,'--steps',str(a.steps),'--profile',a.profile,'--seed',str(seed)]
            for x in a.set: opts.extend(['--set',x])
            with (root/'logs'/f'{w}_{seed}.log').open('wb') as log:
                def invoke(args):
                    result=subprocess.run(cmd+args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                    log.write(result.stdout)
                    result.check_returncode()
                    return result.stdout.decode('utf8').splitlines()[0]
                d=Path(invoke(opts))
                row['run_id']=d.name
                m=json.loads((d/'manifest.json').read_bytes())
                if (m['status'],m['exe_sha256'],m['seed'],m['steps_completed'],m['profile'])!=('COMPLETED',digest,seed,a.steps,a.profile): raise ValueError('Metadata mismatch')
                row.update(completed=True,seconds=m['wall_seconds'],rss=m['peak_rss_bytes'],output_bytes=m['output']['bytes'],config=m['config_sha256'],sha256=m['output']['sha256'])
                invoke(['validate',d.name])
                row['validated']=True
                row['match']=w==1 or refs[seed]==(row['config'],row['sha256'])
        except Exception as exc: row['error']=str(exc)
        return row
    for w in a.workers:
        start=time.monotonic()
        with ThreadPoolExecutor(w) as pool: rows=list(pool.map(job,seeds))
        elapsed=time.monotonic()-start
        for r in rows: append(root/'runs.csv',r)
        times=[r['seconds'] for r in rows if r['completed']]
        valid=sum(r['validated'] for r in rows)
        bad=sum(r['match'] is False for r in rows)
        if w==1:
            first=elapsed
            baseline=st.mean(times) if times else 0
            refs={r['seed']:(r['config'],r['sha256']) for r in rows}
        rate=3600*valid/elapsed
        summary=dict(workers=w,runs=a.runs,completed=len(times),validated=valid,failed=a.runs-valid,hash_mismatches=bad,wall_seconds=elapsed,runs_per_hour=3600*len(times)/elapsed,validated_per_hour=rate,mean_run_seconds=st.mean(times) if times else None,p50_seconds=st.median(times) if times else None,p90_seconds=st.quantiles(times,n=10,method='inclusive')[8] if times else None,peak_single_rss_mib=max(r['rss'] for r in rows)/2**20,output_bytes=sum(r['output_bytes'] for r in rows),speedup=first/elapsed,efficiency=first/elapsed/w,slowdown=st.mean(times)/baseline if baseline and times else None)
        append(root/'summary.csv',summary)
        print(summary,flush=True)
        if valid!=a.runs or bad:
            meta['status']='FAILED'
            save('manifest.json',meta)
            raise SystemExit('Incomplete or divergent benchmark; see runs.csv')
        rates[w]=rate
    recommendation=dict(workers=choose(rates),validated_per_hour=rates,threshold=.95)
    save('recommendation.json',recommendation)
    meta['status']='COMPLETED'
    save('manifest.json',meta)
    print(recommendation)

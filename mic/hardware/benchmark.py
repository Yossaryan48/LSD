import csv, json, os, statistics as st, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock
import psutil
from ..engine.runner import ROOT, select

def register(commands):
    p = commands.add_parser('benchmark')
    p.add_argument('model', choices=['baseline'])
    p.add_argument('--workers', type=int, nargs='+', default=[1,2,3,4])
    for key, default in [('runs',4), ('steps',50), ('seed',1001)]:
        p.add_argument('--'+key, type=int, default=default)
    p.add_argument('--profile', choices=['macro','reference'], default='macro')
    p.add_argument('--set', action='append', default=[])
    p.add_argument('--build-id')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--confirm-ac', action='store_true', help='Confirm only when AC status is unknown')

def choose(rates):
    return min(p for p,q in rates.items() if q >= .95*max(rates.values()))

def plan(a):
    w = a.workers
    if not w or w != sorted(set(w)) or w[0]!=1 or w[-1]>min(4,a.runs) or min(a.steps,a.seed)<1:
        raise ValueError('Use increasing workers starting at 1, up to min(4,runs), positive seed and steps')
    return list(range(a.seed,a.seed+a.runs))

def append(path,row):
    with path.open('a',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,row.keys())
        if not f.tell(): writer.writeheader()
        writer.writerow(row)

def blocked(root,confirm):
    battery = psutil.sensors_battery()
    ac = battery.power_plugged if battery is not None else None
    if not (confirm if ac is None else ac): return 'BLOCKED_POWER'
    if psutil.disk_usage(str(root)).free < 50*2**30: return 'BLOCKED_DISK'
    if psutil.virtual_memory().available < 4*2**30: return 'BLOCKED_RAM'

def counts(rows,total):
    c = Counter(r['status'] for r in rows)
    blocks = {k.lower():c[k] for k in ('BLOCKED_POWER','BLOCKED_RAM','BLOCKED_DISK')}
    return dict(planned=total, started=len(rows)-sum(blocks.values()), not_started=total-len(rows), completed=sum(r['completed'] for r in rows), validated=sum(r['validated'] for r in rows), failed_execution=c['FAILED_EXECUTION'], failed_validation=c['FAILED_VALIDATION'], failed=c['FAILED_EXECUTION']+c['FAILED_VALIDATION'], hash_mismatches=c['HASH_MISMATCH'], **blocks)

def outcome(rows):
    states = {r['status'] for r in rows}
    if 'HASH_MISMATCH' in states: return 'FAILED_REPRODUCIBILITY'
    for k in ('FAILED_EXECUTION','FAILED_VALIDATION','BLOCKED_POWER','BLOCKED_RAM','BLOCKED_DISK'):
        if k in states: return k.replace('BLOCKED','INCOMPLETE')
    return 'COMPLETED'

def run(a):
    seeds = plan(a)
    exe,digest = select(ROOT/'runtime/builds/baseline',a.build_id)
    build = exe.parents[1].name
    base = ROOT/'runtime/benchmarks/baseline'
    base.mkdir(parents=True,exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=base,prefix='benchmark_'))
    print(root,flush=True)
    (root/'logs').mkdir()
    def save(name,obj):
        tmp = root/(name+'.tmp')
        tmp.write_text(json.dumps(obj,indent=2),encoding='utf8')
        tmp.replace(root/name)
    total = len(seeds)*len(a.workers)
    history = []
    def checkpoint(status):
        save('manifest.json',dict(args=vars(a),seeds=seeds,build=build,exe_sha256=digest,status=status,recommendation_available=status=='COMPLETED',**counts(history,total)))
    checkpoint('DRY_RUN' if a.dry_run else 'RUNNING')
    print('Build',build,'seeds',seeds,'workers',a.workers,'steps',a.steps,'jobs',total,flush=True)
    if a.dry_run: return
    env = dict(os.environ,PYTHONIOENCODING='utf-8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    refs, rates = {}, {}
    gate = Lock()
    stop = None
    def job(seed):
        nonlocal stop
        row = dict(workers=w,seed=seed,run_id='',completed=False,validated=False,match=None,seconds=0,rss=0,output_bytes=0,config='',sha256='',error='',status='FAILED_EXECUTION')
        try:
            with gate:
                stop = stop or blocked(root,a.confirm_ac)
                if stop:
                    row.update(status=stop,error=stop)
                    return row
            opts = ['run','baseline','--build-id',build,'--steps',str(a.steps),'--profile',a.profile,'--seed',str(seed)]
            for x in a.set: opts.extend(['--set',x])
            with (root/'logs'/f'{w}_{seed}.log').open('wb') as log:
                def invoke(args):
                    result = subprocess.run([sys.executable,'-m','mic']+args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                    log.write(result.stdout)
                    result.check_returncode()
                    return result.stdout
                d = Path(invoke(opts).decode('utf8').splitlines()[0])
                row['run_id'] = d.name
                m = json.loads((d/'manifest.json').read_bytes())
                if (m['status'],m['exe_sha256'],m['seed'],m['steps_completed'],m['profile']) != ('COMPLETED',digest,seed,a.steps,a.profile): raise ValueError('Metadata mismatch')
                pair = m['config_sha256'],m['output']['sha256']
                if not all(pair): raise ValueError('Missing checksum')
                row.update(completed=True,seconds=m['wall_seconds'],rss=m['peak_rss_bytes'],output_bytes=m['output']['bytes'],config=pair[0],sha256=pair[1],status='FAILED_VALIDATION')
                invoke(['validate',d.name])
                match = w==1 or refs[seed]==pair
                row.update(validated=True,match=match,status='VALIDATED' if match else 'HASH_MISMATCH')
        except Exception as exc: row['error'] = str(exc)
        return row
    for w in a.workers:
        start = time.monotonic()
        rows = []
        with ThreadPoolExecutor(w) as pool:
            for future in as_completed([pool.submit(job,s) for s in seeds]):
                r = future.result()
                append(root/'runs.csv',r)
                history.append(r)
                rows.append(r)
                print(f'[{len(history)}/{total}]',w,r['seed'],r['status'],round(r['seconds'],3),flush=True)
        elapsed = time.monotonic()-start
        c = counts(rows,a.runs)
        status = outcome(rows)
        ok = status=='COMPLETED'
        times = [r['seconds'] for r in rows if r['completed']]
        mean = st.mean(times) if times else None
        if w==1:
            first,baseline = elapsed,mean
            refs = {r['seed']:(r['config'],r['sha256']) for r in rows}
        rate = 3600*c['validated']/elapsed
        summary = dict(workers=w,runs=a.runs,**c,eligible=ok,group_status='COMPLETED' if ok else 'INCOMPLETE',reason=status,wall_seconds=elapsed,runs_per_hour=3600*len(times)/elapsed,validated_per_hour=rate,mean_run_seconds=mean,p50_seconds=st.median(times) if times else None,p90_seconds=st.quantiles(times,n=10,method='inclusive')[8] if len(times)>1 else mean,peak_single_rss_mib=max(r['rss'] for r in rows)/2**20,output_bytes=sum(r['output_bytes'] for r in rows),speedup=first/elapsed if ok else None,efficiency=first/elapsed/w if ok else None,slowdown=mean/baseline if ok and baseline else None)
        append(root/'summary.csv',summary)
        print(summary,flush=True)
        checkpoint('RUNNING' if ok else status)
        if not ok: raise SystemExit(status+'; see runs.csv')
        rates[w] = rate
    recommendation = dict(workers=choose(rates),validated_per_hour=rates,threshold=.95)
    save('recommendation.json',recommendation)
    checkpoint('COMPLETED')
    print(recommendation)

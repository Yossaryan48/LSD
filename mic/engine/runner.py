import csv, hashlib, json, os, re, subprocess, tempfile, time
from .config import ROOT, MODEL, LSDConfig, profiles

def register(commands):
    p = commands.add_parser('run')
    p.add_argument('model', choices=['baseline'])
    p.add_argument('--config', default='Ten_skills-Free_entry-Full_fin.lsd')
    p.add_argument('--build-id')
    p.add_argument('--profile', choices=['reference','macro'], default='reference')
    p.add_argument('--steps', type=int, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--timeout', type=int, default=1200)
    p.add_argument('--set', action='append', default=[])
    p.add_argument('--dry-run', action='store_true')

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def select(base, wanted):
    for path in sorted(base.glob('*/manifest.json'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
        if wanted is not None and path.parent.name != wanted: continue
        data = json.loads(path.read_bytes())
        if data.get('status') != 'BUILT' or data.get('dry_run') is not False: continue
        exe = path.parent/'model/lsdNW.exe'
        if not exe.resolve().is_relative_to(base.resolve()) or not exe.stat().st_size or sha(exe)!=data.get('sha256'):
            raise ValueError('Build integrity failure: '+str(exe))
        return exe,data['sha256']
    raise ValueError('No matching BUILT manifest')

def inspect(path, steps):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader = csv.reader(f)
        header = next(reader,[])
        n = 0
        for n,row in enumerate(reader,1):
            if len(row)!=len(header): raise ValueError('CSV width')
        if not header or n!=steps: raise ValueError('CSV length')
    return dict(rows=n,columns=len(header),bytes=path.stat().st_size,sha256=sha(path),file=path.name)

def run(a):
    import psutil
    if a.timeout<1: raise ValueError('Invalid timeout')
    if a.config not in {p.name for p in MODEL.glob('*.lsd') if p.is_file()}: raise ValueError('Unknown config')
    exe,digest = select(ROOT/'runtime/builds/baseline',a.build_id)
    c = LSDConfig.load(MODEL/a.config)
    for key,value in [('SIM_NUM',1),('SEED',a.seed),('MAX_STEP',a.steps)]: c.set(key,value)
    for spec in a.set:
        key,value = spec.split('=',1)
        if '.' not in key: raise ValueError('Expected Object.Parameter')
        c.set(key,value)
    profile = profiles.apply(c,a.profile)
    base = ROOT/'runtime/runs/baseline'
    base.mkdir(parents=True,exist_ok=True)
    work = base/tempfile.mkdtemp(dir=base,prefix='run_')
    print(work,flush=True)
    cmd = [str(exe),'-f','input.lsd','-e','1','-c','1','-o','results','-t','-p','-z']
    m = dict(model=a.model,build_id=exe.parents[1].name,exe_sha256=digest,command=cmd,config=a.config,source_sha256=hashlib.sha256(c.raw).hexdigest(),profile=a.profile,output_profile=profile,changes=c.changes,seed=a.seed,steps_requested=a.steps,timeout=a.timeout)
    def save(status):
        m['status']=status
        tmp=work/'manifest.tmp'
        tmp.write_text(json.dumps(m,indent=2),encoding='utf8')
        tmp.replace(work/'manifest.json')
        print(status,flush=True)
    try:
        m['runner_head']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        (work/'results').mkdir()
        c.save(work/'input.lsd')
        m['config_sha256']=sha(work/'input.lsd')
        save('PREPARED')
        if a.dry_run: return save('DRY_RUN')
        env=dict(os.environ,PATH=str(ROOT/'gnu/bin')+os.pathsep+os.environ['PATH'])
        save('RUNNING')
        log=work/'run.log'
        start=time.monotonic()
        peak=0
        with log.open('wb') as f:
            proc=subprocess.Popen(cmd,cwd=work,env=env,stdout=f,stderr=subprocess.STDOUT)
            try:
                while proc.poll() is None:
                    if time.monotonic()-start>=a.timeout: raise TimeoutError('Simulation timeout')
                    try: peak=max(peak,psutil.Process(proc.pid).memory_info().rss)
                    except psutil.NoSuchProcess: pass
                    time.sleep(0.1)
            finally:
                if proc.poll() is None: proc.kill()
                m.update(exit_code=proc.wait(),wall_seconds=time.monotonic()-start,peak_rss_bytes=peak)
        text=log.read_text(errors='replace')
        if proc.returncode or f'(seed={a.seed})' not in text or re.findall(r'finished at case (\d+)',text)!=[str(a.steps)]:
            raise ValueError('Check '+str(log))
        m['steps_completed']=a.steps
        m['output']=inspect(work/'results'/f'input_{a.seed}.csv',a.steps)
        save('COMPLETED')
        print(json.dumps(m,indent=2))
    except KeyboardInterrupt:
        save('INTERRUPTED')
        raise SystemExit(130)
    except Exception as exc:
        m['error']=str(exc)
        save('TIMEOUT' if isinstance(exc,TimeoutError) else 'FAILED')
        raise SystemExit(str(exc)) from exc

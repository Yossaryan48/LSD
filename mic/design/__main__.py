import argparse, csv, json, tempfile
from pathlib import Path
from . import plan, bind, export
from .integrity import unique, seal, verify

def options(p):
    p.add_argument('spec',type=Path,nargs='?')
    p.add_argument('--verify',type=Path)
    p.add_argument('--allow-legacy',action='store_true')
    p.add_argument('--out',type=Path)
    p.add_argument('--max-jobs',type=int)
    p.add_argument('--validate-lsd',action='store_true')
    p.add_argument('--build-id')
    p.add_argument('--benchmark-id')
    p.add_argument('--workers',type=int)
    p.add_argument('--hours',type=float)
    p.add_argument('--margin',type=float)

def execute(a):
    if a.verify:
        if a.validate_lsd or any(x is not None for x in (a.spec,a.out,a.max_jobs,a.build_id,a.benchmark_id,a.workers,a.hours,a.margin)): raise ValueError('Verification is read-only')
        return verify(a.verify,a.allow_legacy)
    if not a.spec or a.allow_legacy: raise ValueError('Specify spec or --verify DIR')
    limit = 100000 if a.max_jobs is None else a.max_jobs
    if limit<1 or a.build_id=='' or a.benchmark_id=='': raise ValueError('Invalid limit or empty ID')
    if a.benchmark_id and not a.build_id: raise ValueError('Benchmark requires --build-id')
    if not a.benchmark_id and any(x is not None for x in (a.workers,a.hours,a.margin)): raise ValueError('Budget options require --benchmark-id')
    spec = json.loads(a.spec.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
    if a.build_id:
        from .identity import prepare, jobs
        m = prepare(spec,a.build_id)
    else:
        m = plan(**spec)
        if a.validate_lsd: m = bind(m)
    dest = a.out
    if not dest and not a.benchmark_id: return m
    if dest:
        if m['jobs']>limit: raise ValueError('Job limit exceeded')
        if dest.exists() or dest.is_symlink(): raise FileExistsError(str(dest))
        dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent if dest else None) as tmp:
        stage = Path(tmp)/'plan'
        if not a.build_id:
            export(m,stage)
        else:
            stage.mkdir()
            (stage/'manifest.json').write_text(json.dumps(m,indent=2,sort_keys=True),encoding='utf8')
            if a.benchmark_id:
                from .budget import report
                budget = report(stage,a.benchmark_id,a.workers,8 if a.hours is None else a.hours,.2 if a.margin is None else a.margin)
                (stage/'budget.json').write_text(json.dumps(budget,indent=2,allow_nan=False),encoding='utf8')
                if not dest: return dict(m,budget=budget)
            with (stage/'runs.csv').open('x',newline='',encoding='utf8') as f:
                w = csv.writer(f)
                w.writerow(['experiment_id','parameter_id','seed','steps','profile',*('param.'+k for k in m['factors']),'economic_id','job_id'])
                w.writerows(jobs(m))
        seal(stage)
        if dest.exists() or dest.is_symlink(): raise FileExistsError(str(dest))
        stage.rename(dest)
    return dict(m,budget=budget) if a.benchmark_id else m

def run(p,a):
    try: print(json.dumps(execute(a),indent=2,allow_nan=False))
    except (ArithmeticError,TypeError,ValueError,OSError,IndexError,KeyError,csv.Error,AttributeError) as exc: p.error(str(exc))

if __name__=='__main__':
    parser = argparse.ArgumentParser(prog='python -m mic.design')
    options(parser)
    run(parser,parser.parse_args())

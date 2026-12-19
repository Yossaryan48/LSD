import argparse, csv, json, tempfile
from pathlib import Path
from . import plan, bind, export

def unique(pairs):
    if len(dict(pairs))!=len(pairs): raise ValueError('Duplicate JSON key')
    return dict(pairs)

def options(p):
    p.add_argument('spec',type=Path)
    p.add_argument('--out',type=Path,help='New directory; omit for preview')
    p.add_argument('--max-jobs',type=int,default=100000)
    p.add_argument('--validate-lsd',action='store_true',help='Check scalar overrides and profile in memory')
    p.add_argument('--build-id',help='Schema 3; implies LSD validation')
    p.add_argument('--benchmark-id',help='Reference budget; requires --build-id')
    p.add_argument('--workers',type=int)
    p.add_argument('--hours',type=float)
    p.add_argument('--margin',type=float)

def execute(a):
    if a.max_jobs<1 or a.build_id=='' or a.benchmark_id=='': raise ValueError('Invalid limit or empty ID')
    if a.benchmark_id and not a.build_id: raise ValueError('Benchmark requires --build-id')
    if not a.benchmark_id and any(x is not None for x in (a.workers,a.hours,a.margin)):
        raise ValueError('Budget options require --benchmark-id')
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
        if m['jobs']>a.max_jobs: raise ValueError('Job limit exceeded')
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
        if dest.exists() or dest.is_symlink(): raise FileExistsError(str(dest))
        stage.rename(dest)
    return dict(m,budget=budget) if a.benchmark_id else m

def run(p,a):
    try: print(json.dumps(execute(a),indent=2,allow_nan=False))
    except (ArithmeticError,TypeError,ValueError,OSError,IndexError,KeyError,csv.Error) as exc: p.error(str(exc))

if __name__=='__main__':
    parser = argparse.ArgumentParser(prog='python -m mic.design')
    options(parser)
    run(parser,parser.parse_args())

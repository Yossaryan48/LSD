import argparse, csv, json, math, re, shutil
from fractions import Fraction
from pathlib import Path
from .identity import prepare, unique, config

def estimate(n,k,q,size,hours,margin):
    q,h,m = map(lambda x: Fraction(str(x)), (q,hours,margin))
    if min(n,k,q,size,h)<=0 or n%k or m<0: raise ValueError('Invalid budget inputs')
    cap = int(h*q/(1+m))
    return dict(hours=float(n/q),hours_with_margin=float(n*(1+m)/q),
                csv_bytes=math.ceil(n*size),csv_bytes_with_margin=math.ceil(n*size*(1+m)),
                job_capacity=cap,complete_seed_blocks=cap//k,balanced_capacity=cap-cap%k,
                unused_capacity=cap%k,time_fits_reference=n<=cap)

def load(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)

def check(m,b):
    a = b['args']
    if b['status']!='COMPLETED' or a['dry_run'] is not False or b['validated']!=b['planned'] or not b['recommendation_available']:
        raise ValueError('INCOMPLETE_BENCHMARK')
    issues = [name+'_MISMATCH' for name,x,y in [('BUILD',m['exe_sha256'],b['exe_sha256']),('PROFILE',m['profile'],a['profile']),('HORIZON',m['steps'],a['steps'])] if x!=y]
    if issues: raise ValueError(', '.join(issues))

def report(folder,bid,workers=None,hours=8,margin='0.20'):
    if not re.fullmatch('benchmark_[A-Za-z0-9_-]+',bid): raise ValueError('Invalid benchmark ID')
    m = load(folder/'manifest.json')
    spec = {k:m[k] for k in ('baseline','steps','profile','seeds','factors')}
    if m!=prepare(spec,m['build_id']): raise ValueError('Plan mismatch')
    base = (config.ROOT/'runtime/benchmarks/baseline').resolve()
    root = (base/bid).resolve()
    if root.parent!=base: raise ValueError('Invalid benchmark path')
    b = load(root/'manifest.json')
    check(m,b)
    rec = load(root/'recommendation.json')
    w = rec['workers'] if workers is None else workers
    with (root/'summary.csv').open(encoding='utf-8-sig',newline='') as f:
        group = [r for r in csv.DictReader(f) if int(r['workers'])==w]
    if w<1 or w not in b['args']['workers'] or len(group)!=1: raise ValueError('WORKERS_UNMEASURED')
    r = group[0]
    count = int(r['validated'])
    if r['eligible']!='True' or r['group_status']!='COMPLETED' or count!=b['args']['runs'] or count<1 or count!=int(r['runs']): raise ValueError('Invalid group')
    rate = float(r['validated_per_hour'])
    if not math.isfinite(rate) or rate<=0 or rate!=rec['validated_per_hour'][str(w)] or not math.isclose(rate,3600*count/float(r['wall_seconds'])): raise ValueError('Invalid throughput')
    out = estimate(m['jobs'],m['configurations'],rate,Fraction(int(r['output_bytes']),count),hours,margin)
    free = shutil.disk_usage(config.ROOT).free
    return dict(out,experiment_id=m['experiment_id'],benchmark_id=bid,workers=w,validated_per_hour=rate,
                jobs=m['jobs'],configurations=m['configurations'],window_hours=float(hours),margin=float(margin),
                estimate_quality='REFERENCE_ONLY',reasons=['SOURCE_AND_OVERRIDES_NOT_VERIFIED','HARDWARE_NOT_VERIFIED'],
                benchmark_overrides=b['args']['set'],disk_scope='CSV_ONLY',workspace_bytes=None,
                project_free_bytes=free,csv_fits_reference=free>=out['csv_bytes_with_margin'])

if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('plan',type=Path)
    p.add_argument('--benchmark-id',required=True)
    p.add_argument('--workers',type=int)
    p.add_argument('--hours',type=float,default=8)
    p.add_argument('--margin',type=float,default=.2)
    a = p.parse_args()
    try:
        print(json.dumps(report(a.plan,a.benchmark_id,a.workers,a.hours,a.margin),indent=2,allow_nan=False))
    except (ArithmeticError,ValueError,TypeError,KeyError,OSError,csv.Error,IndexError) as exc:
        p.error(str(exc))

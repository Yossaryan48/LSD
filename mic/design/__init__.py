import csv, hashlib, itertools, json, math, re
from pathlib import Path

def key(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()

def plan(factors,seeds,steps,baseline,profile='macro'):
    if not isinstance(baseline,str) or not baseline.strip() or profile not in ('macro','reference'):
        raise ValueError('Specify baseline identifier and valid profile')
    if type(steps)!=int or steps<1 or not isinstance(seeds,list) or not seeds or any(type(s)!=int or s<1 for s in seeds) or len(set(seeds))!=len(seeds):
        raise ValueError('Positive steps and unique positive integer seeds required')
    if not isinstance(factors,dict) or not factors: raise ValueError('Missing factors')
    grid = {}
    for name,levels in sorted(factors.items()):
        if not re.fullmatch(r'[A-Za-z_]\w*(?:[.][A-Za-z_]\w*)*',name): raise ValueError(name)
        if not isinstance(levels,list) or not levels or any(type(x) not in (int,float) or not math.isfinite(x) for x in levels) or len(set(levels))!=len(levels):
            raise ValueError('Expected unique finite numeric levels: '+name)
        grid[name] = sorted(0 if x==0 else x for x in levels)
    n = math.prod(map(len,grid.values()))
    spec = dict(schema=1,baseline=baseline,steps=steps,profile=profile,seeds=sorted(seeds),factors=grid)
    return dict(**spec,experiment_id=key(spec),configurations=n,jobs=n*len(seeds),status='PLANNED')

def rows(m):
    grid = m['factors']
    for values in itertools.product(*grid.values()):
        params = dict(zip(grid,values))
        pid = key([m['baseline'],params])
        for seed in m['seeds']:
            yield [m['experiment_id'],pid,seed,m['steps'],m['profile'],*values]

def export(m,directory):
    d = Path(directory)
    d.mkdir(parents=True,exist_ok=False)
    with (d/'runs.csv').open('x',newline='',encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(['experiment_id','parameter_id','seed','steps','profile',*('param.'+k for k in m['factors'])])
        w.writerows(rows(m))
    (d/'manifest.json').write_text(json.dumps(m,indent=2,sort_keys=True),encoding='utf8')

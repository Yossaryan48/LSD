import argparse, csv, hashlib, json
from decimal import Decimal
from pathlib import Path
from . import plan, bind, key, rows
from .__main__ import unique
from ..engine import config, runner

def prepare(spec, build_id):
    if not build_id: raise ValueError('Explicit build required')
    m = bind(plan(**spec))
    _, digest = runner.select(config.ROOT/'runtime/builds/baseline', build_id)
    c = config.LSDConfig.load(config.MODEL/m['baseline'])
    if hashlib.sha256(c.raw).hexdigest()!=m['binding']['config_sha256']:
        raise ValueError('Source changed during planning')
    defaults = {k:c.get(k) for k in m['factors']}
    config.profiles.apply(c,m['profile'])
    return dict(m,schema=3,identity_version=1,build_id=build_id,exe_sha256=digest,defaults=defaults,profile_sha256=hashlib.sha256(c.render()).hexdigest())

def jobs(m):
    defaults = {k:Decimal(v) for k,v in m['defaults'].items()}
    for row in rows(m):
        _,_,seed,steps,profile,*values = row
        edits = {k:v for k,v in zip(m['factors'],values) if Decimal(str(v))!=defaults[k]}
        economic = key(['baseline/rng-v1',m['exe_sha256'],m['binding']['config_sha256'],edits,seed,steps])
        job = key(['lsdNW/single/csv-v1',economic,profile,m['profile_sha256']])
        yield [*row,economic,job]

def main():
    p = argparse.ArgumentParser()
    p.add_argument('spec',type=Path)
    p.add_argument('--build-id',required=True)
    p.add_argument('--out',type=Path)
    p.add_argument('--max-jobs',type=int,default=100000)
    a = p.parse_args()
    try:
        m = prepare(json.loads(a.spec.read_text(encoding='utf-8-sig'),object_pairs_hook=unique),a.build_id)
        text = json.dumps(m,indent=2,sort_keys=True)
        if a.out:
            if m['jobs']>a.max_jobs: raise ValueError('Job limit exceeded')
            a.out.mkdir(parents=True,exist_ok=False)
            with (a.out/'runs.csv').open('x',newline='',encoding='utf8') as f:
                w = csv.writer(f)
                w.writerow(['experiment_id','parameter_id','seed','steps','profile',*('param.'+k for k in m['factors']),'economic_id','job_id'])
                w.writerows(jobs(m))
            (a.out/'manifest.json').write_text(text,encoding='utf8')
        print(text)
    except (ValueError,TypeError,OSError,IndexError,OverflowError,KeyError) as exc:
        p.error(str(exc))

if __name__=='__main__': main()

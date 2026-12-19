import csv, hashlib, json, re
from decimal import Decimal
from itertools import zip_longest
from . import plan, key, rows

def require(ok, reason):
    if not ok: raise ValueError(reason)

def unique(pairs):
    require(len(dict(pairs))==len(pairs),'Duplicate JSON key')
    return dict(pairs)

def read(p):
    return json.loads(p.read_bytes(),object_pairs_hook=unique)

def inventory(d):
    names = {p.name for p in d.iterdir()}
    required = {'manifest.json','runs.csv'}
    require(required<=names<=required|{'budget.json','checksums.json'},'Unexpected or missing files')
    require(all(p.is_file() and not p.is_symlink() for p in d.iterdir()),'Regular files required')
    files = {}
    for name in sorted(names-{'checksums.json'}):
        with (d/name).open('rb') as f:
            files[name] = dict(bytes=(d/name).stat().st_size,sha256=hashlib.file_digest(f,'sha256').hexdigest())
    return dict(integrity_schema=1,algorithm='sha256',files=files)

def seal(d):
    data = inventory(d)
    with (d/'checksums.json').open('x',encoding='utf8') as f: json.dump(data,f,indent=2)
    verify(d)

def verify(d,legacy=False):
    data = inventory(d)
    sealed = (d/'checksums.json').exists()
    require(sealed or legacy,'Missing checksums.json')
    if sealed: require(read(d/'checksums.json')==data,'Checksum mismatch')
    m = read(d/'manifest.json')
    s = m['schema']
    require(type(s) is int and s in (1,2,3),'Unknown schema')
    base = plan(**{k:m[k] for k in ('baseline','steps','profile','factors','seeds')})
    digest = lambda v: re.fullmatch('[a-f0-9]{64}',v)
    if s>=2:
        b = m['binding']
        require(b['type']=='LSD_VALIDATED' and digest(b['config_sha256']) and b['parameters_checked']==len(base['factors']),'Binding')
        base.update(schema=s,binding=b,experiment_id=key([2,base['experiment_id'],b]))
    header = ['experiment_id','parameter_id','seed','steps','profile',*('param.'+k for k in base['factors'])]
    stream = rows
    if s==3:
        from .identity import jobs as stream
        require(m['identity_version']==1 and m['build_id'] and digest(m['exe_sha256']) and digest(m['profile_sha256']),'Build metadata')
        require(set(m['defaults'])==set(base['factors']) and all(Decimal(x).is_finite() for x in m['defaults'].values()),'Defaults')
        base.update({k:m[k] for k in ('identity_version','build_id','exe_sha256','profile_sha256','defaults')})
        header += ['economic_id','job_id']
    require(key(base)==key(m),'Manifest mismatch')
    with (d/'runs.csv').open(encoding='utf8',newline='') as f:
        reader = csv.reader(f,strict=True)
        require(next(reader,None)==header,'CSV header')
        for i,(actual,expected) in enumerate(zip_longest(reader,stream(base)),1):
            require(expected is not None and actual==list(map(str,expected)),f'CSV row {i}')
    if 'budget.json' in data['files']:
        budget = read(d/'budget.json')
        require(s==3 and all(budget[k]==m[k] for k in ('experiment_id','jobs','configurations')),'Budget link')
    return dict(artifact_integrity='PASS' if sealed else 'LEGACY_UNSEALED',semantic_validation='PASS',environment_compatibility='NOT_CHECKED',schema=s,rows_verified=base['jobs'])

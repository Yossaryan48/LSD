import argparse, json
from pathlib import Path
from . import plan, export

def unique(pairs):
    if len(dict(pairs))!=len(pairs): raise ValueError('Duplicate JSON key')
    return dict(pairs)

p = argparse.ArgumentParser(description='Plan only; no validation against LSD. JSON: baseline, steps, seeds, factors, optional profile')
p.add_argument('spec',type=Path)
p.add_argument('--out',type=Path,help='New directory; omit to preview only')
p.add_argument('--max-jobs',type=int,default=100000)
a = p.parse_args()
try:
    m = plan(**json.loads(a.spec.read_text(encoding='utf-8-sig'),object_pairs_hook=unique))
    print(json.dumps(m,indent=2))
    if a.out:
        if m['jobs']>a.max_jobs: raise ValueError('Job limit exceeded')
        export(m,a.out)
except (TypeError,ValueError,OSError,OverflowError) as exc:
    p.error(str(exc))

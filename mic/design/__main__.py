import argparse, json
from pathlib import Path
from . import plan, export, bind

def unique(pairs):
    if len(dict(pairs))!=len(pairs): raise ValueError('Duplicate JSON key')
    return dict(pairs)

def options(p):
    p.add_argument('spec',type=Path,help='JSON: baseline, steps, seeds, factors, optional profile')
    p.add_argument('--out',type=Path,help='New directory; omit to preview only')
    p.add_argument('--max-jobs',type=int,default=100000)
    p.add_argument('--validate-lsd',action='store_true',help='Use exact baseline .lsd filename; check scalar edits and profile in memory, not economic domains')

def run(p,a):
    try:
        m = plan(**json.loads(a.spec.read_text(encoding='utf-8-sig'),object_pairs_hook=unique))
        if a.validate_lsd: m = bind(m)
        if a.out:
            if m['jobs']>a.max_jobs: raise ValueError('Job limit exceeded')
            export(m,a.out)
        print(json.dumps(m,indent=2))
    except (TypeError,ValueError,OSError,OverflowError,IndexError) as exc:
        p.error(str(exc))

if __name__=='__main__':
    parser = argparse.ArgumentParser(prog='python -m mic.design')
    options(parser)
    run(parser,parser.parse_args())

import csv, json, math, statistics, tempfile
from collections import Counter
from ..engine.runner import ROOT, sha

RULES = '''GDPnom C Inom dNnom
GDPreal Ireal Creal
A GDPreal L
dGDP GDPreal
C S2
Sav Cd C
Deb BondsB BondsCB
DebGDP Deb GDPnom
DefP G Tax
DefPgdp DefP GDPnom
L L1 L2
U L Ls
W W1 W2
Def DefP PiCB Gbail rBonds BondsB BondsCB rRes DepoG
Tax Tax1 Tax2 TaxB TaxW TaxDiv
Div Div1 Div2 DivB
testSFC'''.splitlines()
EVENTS = 'Gbail Bfail BadDeb BadDeb1 BadDeb2 exit1fail exit2fail'.split()
EXTRA = 'SavAcc K RD inn imi Gini wGini HH1 HH2 HHb F1 F2'.split()

def assess(data):
    checks = {}
    status = 'VALIDATED'
    for i,line in enumerate(RULES,1):
        name,*keys = line.split()
        missing = sorted(set(line.split())-data.keys())
        key = 'SFC-01' if i==17 else f'ACC-{i:02}'
        c = checks[key] = dict(variable=name,missing=missing)
        if missing:
            c['status']='SKIPPED' if i in (15,16) else 'INCOMPLETE'
            if c['status']=='INCOMPLETE' and status!='INVALID': status='INCOMPLETE'
            continue
        a = 0 if i==17 else 0.001 if i==6 else 1e-9 if i in (3,4,8,10,12) else 1e-8
        b = 0 if i==17 else 1e-9
        errors=[]
        for t,y in enumerate(data[name]):
            x=[data[k][t] for k in keys]
            if i==14:
                if not t: continue
                g,r,h,j,s,d=[data[k][t-1] for k in keys[2:]]
                x=[x[0],-x[1],g,r*h,r*j,-s*d]
            elif i in (3,8,10,12):
                if x[1]<=0:
                    if i==3 and x[1]==0: continue
                    raise ValueError(f'{name} denominator at {t+1}')
                q=x[0]/x[1]
                x=[1,-q] if i==12 else [q]
            elif i==4: x=[math.log(x[0])-math.log(data['GDPreal'][t-1]) if t else 0]
            elif i in (6,9): x[1]=-x[1]
            expected=math.fsum(x)
            if i in (1,2): expected=max(1,expected)
            e=abs(y-expected)
            limit=a+b*(abs(y)+sum(map(abs,x)))
            if not math.isfinite(e+limit): raise ValueError(name)
            errors.append((e/limit if limit else e,t+1,e,e>limit))
        worst=max(errors,default=(0,None,0,False))
        n=sum(z[3] for z in errors)
        c.update(status='FAIL' if n else 'PASS' if errors else 'SKIPPED',observations=len(errors),skipped_observations=len(data[name])-len(errors),violations=n,max_abs_residual=max((z[2] for z in errors),default=None),max_scaled_residual=worst[0] if b else None,worst_period=worst[1],absolute_tolerance=a,relative_tolerance=b)
        if n: status='INVALID'
    events={k:dict(periods=[t for t,v in enumerate(data[k],1) if v],maximum=max(data[k])) for k in EVENTS if k in data}
    review=any(v['periods'] for k,v in events.items() if k in ('Gbail','Bfail','exit1fail','exit2fail')) or any(1 in data.get(k,[]) for k in ('GDPnom','GDPreal'))
    stats={k:dict(first=v[0],last=v[-1],minimum=min(v),maximum=max(v),mean=statistics.mean(v),standard_deviation=statistics.pstdev(v)) for k,v in data.items()}
    return dict(status=status,checks=checks,events=events,statistics=stats,diagnostic_status='REVIEW' if review else 'CLEAR')

def validate(d,m):
    out=m['output']
    p=d/'results'/('input_'+str(int(m['seed']))+'.csv')
    if m['exit_code'] or m['steps_requested']!=m['steps_completed'] or out['file']!=p.name: raise ValueError('metadata')
    if sha(d/'input.lsd')!=m['config_sha256'] or sha(p)!=out['sha256']: raise ValueError('hash')
    with p.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.reader(f)
        h=next(rows,[])
        counts=Counter(h)
        wanted=set(' '.join(RULES).split()+EVENTS+EXTRA)
        if m['profile']=='macro': wanted.update(h)
        if not h or len(h)!=out['columns'] or any(counts[k]>1 for k in wanted): raise ValueError('header')
        cols={k:j for j,k in enumerate(h) if k in wanted}
        data={k:[] for k in cols}
        n=0
        for n,row in enumerate(rows,1):
            if len(row)!=len(h): raise ValueError('width')
            for k,j in cols.items():
                v=float(row[j])
                if not math.isfinite(v): raise ValueError(f'{k} at {n}')
                data[k].append(v)
        if not n or n!=out['rows'] or n!=m['steps_requested']: raise ValueError('length')
    return assess(data)

def run(run_id):
    base=(ROOT/'runtime/runs/baseline').resolve()
    result=[]
    for d in sorted(base.glob('run_*')):
        if not d.is_dir() or d.resolve()!=d or (run_id and d.name!=run_id): continue
        try:
            p=d/'manifest.json'
            m=json.loads(p.read_bytes())
            if m['status']!='COMPLETED': continue
            report=dict(version=1,run_id=d.name,manifest_sha256=sha(p),validator_sha256=sha(type(d)(__file__)))
            try: report.update(validate(d,m))
            except (OSError,KeyError) as e: report.update(status='INCOMPLETE',error=str(e))
            except (ValueError,ArithmeticError,TypeError,csv.Error) as e: report.update(status='INVALID',error=str(e))
            with tempfile.NamedTemporaryFile('w',dir=d,delete=False) as f:
                json.dump(report,f,indent=2,allow_nan=False)
            type(d)(f.name).replace(d/'validation.json')
            print(d.name,report['status'],report.get('diagnostic_status',report.get('error')))
            result.append(report['status']=='VALIDATED')
        except (OSError,ValueError,KeyError,TypeError) as e:
            print(d.name,e)
            result.append(False)
    if not result: print('No matching completed runs')
    return 0 if result and all(result) else 1

import csv,json,sqlite3,tempfile,shutil
from pathlib import Path
from contextlib import closing
from .design import key,rows
from .design.identity import jobs
from .design.integrity import verify,inventory,read,require

DDL='''CREATE TABLE registry_metadata(version INTEGER PRIMARY KEY CHECK(version=1));
CREATE TABLE experiments(id TEXT PRIMARY KEY NOT NULL, definition TEXT NOT NULL);
CREATE TABLE experiment_plans(id TEXT PRIMARY KEY NOT NULL, experiment TEXT NOT NULL REFERENCES experiments, integrity TEXT NOT NULL, manifest TEXT NOT NULL);
CREATE TABLE parameter_sets(id TEXT PRIMARY KEY NOT NULL, factors TEXT NOT NULL);
CREATE TABLE economic_realizations(id TEXT PRIMARY KEY NOT NULL, seed TEXT NOT NULL, steps TEXT NOT NULL);
CREATE TABLE jobs(id TEXT PRIMARY KEY NOT NULL, economic TEXT NOT NULL REFERENCES economic_realizations, profile TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE experiment_jobs(plan TEXT NOT NULL REFERENCES experiment_plans, ordinal INTEGER NOT NULL, parameters TEXT NOT NULL REFERENCES parameter_sets, seed TEXT NOT NULL, job TEXT REFERENCES jobs, PRIMARY KEY(plan,ordinal));
CREATE INDEX by_job ON experiment_jobs(job);
CREATE TABLE attempts(job TEXT NOT NULL REFERENCES jobs, attempt INTEGER NOT NULL CHECK(attempt>0), status TEXT NOT NULL, PRIMARY KEY(job,attempt));
CREATE TABLE budget_snapshots(id TEXT PRIMARY KEY NOT NULL, plan TEXT NOT NULL REFERENCES experiment_plans, budget TEXT NOT NULL);
INSERT INTO registry_metadata VALUES(1);'''
TABLES=[s.split()[2].split('(')[0] for s in DDL.splitlines() if s.startswith('CREATE TABLE')]

def dump(x): return json.dumps(x,sort_keys=True,allow_nan=False)

def put(c,t,*values):
    marks=','.join('?' for _ in values)
    if not c.execute(f'INSERT INTO {t} VALUES({marks}) ON CONFLICT DO NOTHING',values).rowcount:
        where='id=?' if t!='experiment_jobs' else 'plan=? AND ordinal=?'
        old=c.execute(f'SELECT * FROM {t} WHERE '+where,values[:where.count('?')]).fetchone()
        require(old==values,t+' conflict')

def ingest(c,d,legacy):
    with tempfile.TemporaryDirectory() as tmp:
        snap=Path(tmp)
        before=inventory(d)
        for f in d.iterdir(): shutil.copyfile(f,snap/f.name)
        status=verify(snap,legacy)['artifact_integrity']
        require(before==inventory(snap),'Archive changed')
        m=read(snap/'manifest.json')
        e=m['experiment_id']; pid=key([m,status]); full=m['schema']==3
        start=c.total_changes
        put(c,'experiments',e,dump({k:m.get(k) for k in ('baseline','profile','steps','seeds','factors','binding')}))
        put(c,'experiment_plans',pid,e,status,dump(m))
        for i,r in enumerate(jobs(m) if full else rows(m)):
            _,param,seed,steps,profile,*v=r
            job=None
            if full:
                job=v.pop(); economic=v.pop()
                put(c,'economic_realizations',economic,str(seed),str(steps))
                put(c,'jobs',job,economic,profile,m['profile_sha256'])
            put(c,'parameter_sets',param,dump(dict(zip(m['factors'],map(str,v)))))
            put(c,'experiment_jobs',pid,i,param,str(seed),job)
        if (snap/'budget.json').exists():
            b=read(snap/'budget.json'); put(c,'budget_snapshots',key([pid,b]),pid,dump(b))
        return dict(plan=pid,inserted=c.total_changes-start,integrity=status)

def run(db,cmd,target=None,legacy=False):
    if cmd=='init': db.parent.mkdir(parents=True,exist_ok=True)
    mode={'init':'rwc','import':'rw'}.get(cmd,'ro')
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode='+mode,uri=True)) as c,c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN' if mode=='ro' else 'BEGIN IMMEDIATE')
        if cmd=='init' and not c.execute('SELECT 1 FROM sqlite_master').fetchone():
            for sql in DDL.splitlines(): c.execute(sql)
        require(c.execute('SELECT * FROM registry_metadata').fetchall()==[(1,)],'Unsupported registry')
        if cmd=='import': return ingest(c,Path(target),legacy)
        if cmd=='list': return [r[0] for r in c.execute('SELECT id FROM experiments ORDER BY id')]
        if cmd=='show':
            plans=c.execute('SELECT id,integrity,manifest FROM experiment_plans WHERE experiment=?',(target,)).fetchall()
            require(plans,'Unknown experiment')
            return [dict(plan=p,integrity=s,manifest=json.loads(m)) for p,s,m in plans]
        if cmd=='verify':
            require(c.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not c.execute('PRAGMA foreign_key_check').fetchone(),'Integrity failure')
            for p,m,n in c.execute('SELECT id,manifest,(SELECT count(*) FROM experiment_jobs WHERE plan=id) FROM experiment_plans'):
                require(json.loads(m)['jobs']==n,p)
        return {t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in TABLES[1:]}

def register(p):
    p.add_argument('--db',type=Path,default=Path('runtime/registry/ks_mic.sqlite3'))
    sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','status','verify','list'): sub.add_parser(cmd)
    sub.add_parser('show').add_argument('target')
    imp=sub.add_parser('import'); imp.add_argument('target'); imp.add_argument('--allow-legacy',dest='legacy',action='store_true')

def main(p,a):
    try: print(json.dumps(run(a.db,a.cmd,getattr(a,'target',None),getattr(a,'legacy',False)),indent=2))
    except (sqlite3.Error,ValueError,OSError,KeyError,TypeError,csv.Error,ArithmeticError) as exc: p.error(str(exc))

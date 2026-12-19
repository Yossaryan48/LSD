import argparse,json,sqlite3,time,uuid,hashlib
from pathlib import Path
from contextlib import closing
from .design.integrity import require,read
from .engine import runner as r
from .validation import economic

DDL=['CREATE TABLE recovery_version(v INTEGER PRIMARY KEY CHECK(v=1))','INSERT INTO recovery_version VALUES(1)','ALTER TABLE attempts ADD COLUMN owner TEXT','ALTER TABLE attempts ADD COLUMN token TEXT','ALTER TABLE attempts ADD COLUMN expires INTEGER','ALTER TABLE attempts ADD COLUMN started INTEGER','ALTER TABLE attempts ADD COLUMN ended INTEGER','ALTER TABLE attempts ADD COLUMN evidence TEXT','CREATE UNIQUE INDEX lease_token ON attempts(token)',"CREATE UNIQUE INDEX live ON attempts(job) WHERE status IN ('CLAIMED','RUNNING')"]

def check(d,m,params,seed):
    a=read(d/'manifest.json')
    require(a['status']=='COMPLETED' and a['model']=='baseline' and a['seed']==int(seed) and a['steps_requested']==m['steps'] and a['profile']==m['profile'] and a['exe_sha256']==m['exe_sha256'] and a['source_sha256']==m['binding']['config_sha256'],'Wrong run')
    path=r.MODEL/m['baseline']
    require(path.parent==r.MODEL and r.sha(path)==a['source_sha256'],'Source mismatch')
    c=r.LSDConfig.load(path)
    for k,v in [('SIM_NUM',1),('SEED',int(seed)),('MAX_STEP',m['steps']),*params.items()]: c.set(k,v)
    r.profiles.apply(c,m['profile'])
    require(hashlib.sha256(c.render()).hexdigest()==a['config_sha256'],'Wrong input')
    return economic.validate(d,a)['status']

def run(db,action,job=None,owner=None,token=None,directory=None):
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
        c.execute('PRAGMA foreign_keys=ON'); c.execute('BEGIN IMMEDIATE')
        require(c.execute('SELECT version FROM registry_metadata').fetchall()==[(1,)],'Registry version')
        if action=='migrate' and not c.execute("SELECT 1 FROM sqlite_master WHERE name='recovery_version'").fetchone():
            for sql in DDL: c.execute(sql)
        require(c.execute('SELECT v FROM recovery_version').fetchall()==[(1,)],'Recovery version')
        now=int(time.time())
        if action=='migrate': return {'version':1}
        if action=='status': return dict(c.execute('SELECT status,count(*) FROM attempts GROUP BY status'))
        if action=='recover':
            return {'interrupted':c.execute("UPDATE attempts SET status='INTERRUPTED',ended=? WHERE expires<=? AND status IN ('CLAIMED','RUNNING')",(now,now)).rowcount}
        plan=c.execute("SELECT manifest,factors,seed FROM experiment_jobs e JOIN experiment_plans p ON p.id=e.plan JOIN parameter_sets s ON s.id=e.parameters WHERE job=? AND integrity='PASS' ORDER BY plan LIMIT 1",(job,)).fetchone()
        require(plan,'No sealed job')
        last=c.execute('SELECT attempt,status,owner,token,expires FROM attempts WHERE job=? ORDER BY attempt DESC LIMIT 1',(job,)).fetchone()
        require(owner and owner.strip(),'Owner required')
        if action=='claim':
            require(not last or (last[1] in ('FAILED','INTERRUPTED') and last[0]<3),'Unavailable')
            n=last[0]+1 if last else 1; t=uuid.uuid4().hex
            c.execute("INSERT INTO attempts(job,attempt,status,owner,token,expires,started) VALUES(?,?,'CLAIMED',?,?,?,?)",(job,n,owner,t,now+300,now))
            return dict(attempt=n,token=t,expires=now+300)
        require(last and token and last[2:4]==(owner,token) and last[1] in ('CLAIMED','RUNNING') and last[4]>now,'Inactive lease')
        evidence=None
        if action=='heartbeat': state=last[1]
        elif action=='start' and last[1]=='CLAIMED': state='RUNNING'
        elif action=='fail': state='FAILED'
        elif action=='finish' and last[1]=='RUNNING' and directory:
            d=Path(directory).resolve(); evidence=str(d)
            verdict=check(d,json.loads(plan[0]),json.loads(plan[1]),plan[2])
            state='COMPLETED' if verdict=='VALIDATED' else 'INVALID'
        else: raise ValueError('Invalid transition')
        end=int(time.time()); require(end<last[4],'Lease expired')
        active=state in ('CLAIMED','RUNNING')
        c.execute('UPDATE attempts SET status=?,expires=?,ended=?,evidence=? WHERE token=?',(state,end+300 if active else None,None if active else end,evidence,token))
        return dict(status=state)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('db'); p.add_argument('action',choices='migrate status claim start heartbeat fail finish recover'.split())
    for k in ('job','owner','token','directory'): p.add_argument('--'+k)
    try: print(json.dumps(run(**vars(p.parse_args()))))
    except (ValueError,OSError,sqlite3.Error,KeyError,TypeError) as exc: p.error(str(exc))

import argparse,csv,json,math,sqlite3,tempfile
from contextlib import closing,ExitStack
from pathlib import Path
from .design.integrity import read,require
from .engine.runner import sha

def panel(path,steps,job):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.reader(f,strict=True); h=next(rd,[])
        require(h and all(x.strip() for x in h) and len(set(h))==len(h) and not {'job_id','period'}.intersection(h),'Header')
        n=0
        for n,row in enumerate(rd,1):
            require(len(row)==len(h) and n<=steps,'Width or length')
            values=list(map(float,row)); require(all(map(math.isfinite,values)),'Nonfinite')
            yield dict(job_id=job,period=n,**dict(zip(h,values)))
        require(n==steps,'Incomplete series')

def export(db,plan,out):
    import pyarrow as pa,pyarrow.parquet as pq
    require(not out.exists() and not out.is_symlink(),'Destination exists')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp,closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        d=Path(tmp)/'dataset'; d.mkdir(); c.execute('BEGIN')
        row=c.execute("SELECT manifest FROM experiment_plans WHERE id=? AND integrity='PASS'",(plan,)).fetchone()
        require(row,'Sealed plan required'); m=json.loads(row[0]); require(m['schema']==3,'Schema 3 required')
        meta=[]; params={}; seen=set(); header=None; batch=[]
        sql='SELECT e.job,e.seed,e.parameters,s.factors,j.economic,a.evidence,a.status FROM experiment_jobs e JOIN parameter_sets s ON s.id=e.parameters JOIN jobs j ON j.id=e.job LEFT JOIN attempts a ON a.job=e.job AND a.attempt=(SELECT max(attempt) FROM attempts WHERE job=e.job) WHERE e.plan=? ORDER BY e.ordinal'
        with ExitStack() as stack:
            for job,seed,p,f,e,path,status in c.execute(sql,(plan,)):
                require(status=='COMPLETED' and path and job not in seen,'Incomplete or duplicate job'); seen.add(job)
                root=Path(path); a=read(root/'manifest.json'); name='input_'+str(int(seed))+'.csv'; src=root/'results'/name
                require(a['status']=='COMPLETED' and a['exit_code']==0 and a['seed']==int(seed) and a['steps_completed']==a['steps_requested']==m['steps'] and a['profile']==m['profile'] and a['exe_sha256']==m['exe_sha256'] and a['source_sha256']==m['binding']['config_sha256'],'Run mismatch')
                require(a['output']['file']==name and sha(src)==a['output']['sha256'] and sha(root/'input.lsd')==a['config_sha256'],'Source integrity')
                for obs in panel(src,m['steps'],job):
                    if header is None:
                        header=list(obs); schema=pa.schema([(k,pa.string() if k=='job_id' else pa.int64() if k=='period' else pa.float64()) for k in header]); writer=stack.enter_context(pq.ParquetWriter(d/'observations.parquet',schema))
                    require(list(obs)==header,'Inconsistent columns'); batch.append(obs)
                    if len(batch)==4096: writer.write_table(pa.Table.from_pylist(batch,schema=schema)); batch.clear()
                require(sha(src)==a['output']['sha256'],'CSV changed')
                meta.append(dict(job_id=job,seed=int(seed),parameter_id=p,economic_id=e,experiment_id=m['experiment_id'],plan_id=plan,csv_sha256=a['output']['sha256']))
                params[p]=json.loads(f)
            require(meta and len(meta)==m['jobs'],'Job count')
            if batch: writer.write_table(pa.Table.from_pylist(batch,schema=schema))
        pq.write_table(pa.Table.from_pylist(meta),d/'metadata.parquet')
        pq.write_table(pa.Table.from_pylist([dict(parameter_id=p,name=k,value=str(v)) for p,f in params.items() for k,v in f.items()],schema=pa.schema([(k,pa.string()) for k in ('parameter_id','name','value')])),d/'parameters.parquet')
        info=dict(version=1,plan_id=plan,manifest=m,rows=len(meta)*m['steps'])
        (d/'manifest.json').write_text(json.dumps(info,indent=2),encoding='utf8')
        hashes={x.name:sha(x) for x in d.iterdir()}; (d/'checksums.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
        require(not out.exists() and not out.is_symlink(),'Destination exists'); d.rename(out); return info['rows']

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--db',type=Path,required=True); p.add_argument('--plan',required=True); p.add_argument('--out',type=Path,required=True)
    try: print(export(**vars(p.parse_args())))
    except ImportError: p.error('Install pyarrow')
    except (ValueError,OSError,sqlite3.Error,KeyError,csv.Error) as exc: p.error(str(exc))

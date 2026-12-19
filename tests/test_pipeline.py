import json,sqlite3,sys,tempfile,threading,unittest,subprocess,shutil
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from mic import design,registry,recovery,schedule,data
from mic.design import integrity,identity
from mic.design.__main__ import execute

class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve(); self.db=self.root/'r.db'
        spec=dict(baseline='synthetic.lsd',steps=1025,seeds=[1,2],factors={'X.A':[1,2]})
        src=self.root/'spec.json'; src.write_text(json.dumps(spec))
        m=design.plan(**spec); b=dict(type='LSD_VALIDATED',config_sha256='a'*64,parameters_checked=1)
        m.update(schema=3,binding=b,experiment_id=design.key([2,m['experiment_id'],b]),identity_version=1,build_id='fake',exe_sha256='b'*64,profile_sha256='c'*64,defaults={'X.A':'0'})
        d=self.root/'plan'
        with patch.object(identity,'prepare',return_value=m):
            execute(SimpleNamespace(spec=src,out=d,build_id='fake',verify=None,allow_legacy=False,max_jobs=4,benchmark_id=None,workers=None,hours=None,margin=None))
        self.assertEqual(integrity.verify(d)['rows_verified'],4)
        registry.run(self.db,'init'); pid=registry.run(self.db,'import',d)['plan']; recovery.run(self.db,'migrate')
        self.a=SimpleNamespace(db=self.db,plan=pid,execute=True,resume=False,max_jobs=4,workers=4,hours=1,ram=0,disk=0,timeout=10)
        self.j=next(iter(schedule.queue(self.db,pid)[1]))
        self.supervise=schedule.supervise

    def fake(self,cmd,beat,stop,timeout):
        seed=int(cmd[cmd.index('--seed')+1]); x=int(cmd[-1].split('=')[1]); beat()
        d=self.root/'runtime/runs/baseline'/f'run_{x}_{seed}'; (d/'results').mkdir(parents=True)
        src=d/'results'/f'input_{seed}.csv'; inp=d/'input.lsd'; inp.write_text('fixture')
        code="import sys; from pathlib import Path; p=Path(sys.argv[1]); p.write_text('Y'+chr(10)+(sys.argv[2]+chr(10))*1025); print(p.parent.parent)"
        self.supervise([sys.executable,'-c',code,str(src),str(10*x+seed)],beat,stop,timeout)
        a=dict(status='COMPLETED',exit_code=0,seed=seed,profile='macro',steps_requested=1025,steps_completed=1025,source_sha256='a'*64,exe_sha256='b'*64,config_sha256=data.sha(inp),output=dict(file=src.name,sha256=data.sha(src)))
        (d/'manifest.json').write_text(json.dumps(a)); return d

    def dispatch(self,worker):
        with patch.object(schedule,'ROOT',self.root),patch.object(schedule,'supervise',side_effect=worker),patch.object(recovery,'check',return_value='VALIDATED'):
            schedule.dispatch(self.a)

    def test_panel(self):
        import pyarrow.parquet as pq
        barrier=threading.Barrier(4,timeout=15)
        def parallel(*args):
            barrier.wait(); return self.fake(*args)
        self.dispatch(parallel); self.dispatch(self.fake)
        self.assertEqual(recovery.run(self.db,'status'),{'COMPLETED':4})
        out=self.root/'dataset'; self.assertEqual(data.export(self.db,self.a.plan,out),4100)
        load=lambda name:pq.read_table(out/(name+'.parquet')).to_pylist()
        meta={r['job_id']:r for r in load('metadata')}; factors={r['parameter_id']:int(r['value']) for r in load('parameters')}
        obs=load('observations'); self.assertEqual((len(meta),len(factors),len(obs)),(4,2,4100))
        self.assertEqual({(r['job_id'],r['period']) for r in obs},{(j,i) for j in meta for i in range(1,1026)})
        for r in obs:
            m=meta[r['job_id']]; self.assertEqual(r['Y'],10*factors[m['parameter_id']]+m['seed'])
        for name,h in integrity.read(out/'checksums.json').items(): self.assertEqual(data.sha(out/name),h)
        if shutil.which('Rscript'):
            code="if(!requireNamespace('arrow',quietly=TRUE)) quit(status=42); x=arrow::read_parquet(commandArgs(TRUE)[1]); stopifnot(nrow(x)==4100,length(unique(x$job_id))==4)"
            rc=subprocess.run(['Rscript','--vanilla','-e',code,str(out/'observations.parquet')],timeout=60).returncode
            if rc!=42: self.assertEqual(rc,0)
            print('R Arrow:', 'unavailable' if rc==42 else 'PASS')
        else: print('Rscript unavailable')
        next(self.root.glob('runtime/**/input_1.csv')).write_text('broken')
        with self.assertRaises(ValueError): data.export(self.db,self.a.plan,self.root/'bad')
        self.assertFalse((self.root/'bad').exists())

    def test_claim(self):
        gate=threading.Barrier(4,timeout=10)
        def claim(i):
            gate.wait()
            try: return recovery.run(self.db,'claim',self.j,str(i))['attempt']
            except ValueError as e: self.assertEqual(str(e),'Unavailable'); return 0
        with ThreadPoolExecutor(4) as pool: self.assertEqual(sum(pool.map(claim,range(4))),1)
        self.assertEqual(registry.run(self.db,'verify')['attempts'],1)

    def test_limits(self):
        self.a.max_jobs=1
        for field in ('ram','disk'):
            setattr(self.a,field,10**12)
            with self.assertRaisesRegex(ValueError,'Resource floor'): self.dispatch(self.fake)
            setattr(self.a,field,0)
        self.assertEqual(recovery.run(self.db,'status'),{})
        self.dispatch(self.fake); self.assertEqual(recovery.run(self.db,'status'),{'COMPLETED':1})

    def test_resume(self):
        self.a.max_jobs=1
        def crash(*args): raise TimeoutError('fixture')
        with self.assertRaises(TimeoutError): self.dispatch(crash)
        with sqlite3.connect(self.db) as c: c.execute('UPDATE attempts SET expires=0')
        c.close(); self.assertEqual(recovery.run(self.db,'recover')['interrupted'],1)
        self.a.resume=True; self.dispatch(self.fake)
        self.assertEqual(recovery.run(self.db,'status'),{'INTERRUPTED':1,'COMPLETED':1})
        self.assertEqual(schedule.queue(self.db,self.a.plan)[1][self.j][2:],(2,'COMPLETED'))

    def test_lost_lease(self):
        self.a.max_jobs=1
        def expire(*args):
            with sqlite3.connect(self.db) as c: c.execute('UPDATE attempts SET expires=0')
            c.close(); return 'VALIDATED'
        with patch.object(schedule,'ROOT',self.root),patch.object(schedule,'supervise',side_effect=self.fake),patch.object(recovery,'check',side_effect=expire):
            with self.assertRaisesRegex(ValueError,'Lease lost'): schedule.dispatch(self.a)
        self.assertEqual(recovery.run(self.db,'status'),{'RUNNING':1})

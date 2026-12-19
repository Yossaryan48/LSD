import unittest,tempfile,sqlite3,json,importlib.util
from pathlib import Path
from mic.data import panel,export,sha,read
from mic.registry import run,put

class Data(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d=Path(t.name); self.f=self.d/'results/input_1.csv'; self.f.parent.mkdir(); self.f.write_text('Y\n1\n2\n')
    def test_period(self): self.assertEqual(list(panel(self.f,2,'j'))[-1],dict(job_id='j',period=2,Y=2.0))
    def test_bad(self):
        for text in ('Y\n1','Y\nnan\n1','Y,Y\n1,2\n3,4','Y\n1\n2\n3'):
            self.f.write_text(text)
            with self.assertRaises(ValueError): list(panel(self.f,2,'j'))
    @unittest.skipUnless(importlib.util.find_spec('pyarrow'),'Install pyarrow')
    def test_export(self):
        import pyarrow.parquet as pq
        db=self.d/'db'; out=self.d/'out'; run(db,'init'); inp=self.d/'input.lsd'; inp.write_text('fixture')
        m=dict(schema=3,steps=2,jobs=1,experiment_id='e',binding=dict(config_sha256='s'),profile='macro',exe_sha256='x')
        a=dict(status='COMPLETED',exit_code=0,seed=1,steps_requested=2,steps_completed=2,profile='macro',exe_sha256='x',source_sha256='s',config_sha256=sha(inp),output=dict(file=self.f.name,sha256=sha(self.f)))
        (self.d/'manifest.json').write_text(json.dumps(a))
        with sqlite3.connect(db) as c:
            c.execute('ALTER TABLE attempts ADD COLUMN evidence TEXT')
            for t,v in [('experiments',('e','{}')),('experiment_plans',('p','e','PASS',json.dumps(m))),('parameter_sets',('s','{"A":"1"}')),('economic_realizations',('r','1','2')),('jobs',('j','r','macro','d')),('experiment_jobs',('p',0,'s','1','j')),('attempts',('j',1,'COMPLETED',str(self.d)))]: put(c,t,*v)
        c.close(); self.assertEqual(export(db,'p',out),2); self.assertEqual(pq.read_table(out/'observations.parquet')['Y'].to_pylist(),[1,2])
        for name,h in read(out/'checksums.json').items(): self.assertEqual(sha(out/name),h)
        with self.assertRaises(ValueError): export(db,'p',out)
        self.f.write_text('changed')
        with self.assertRaises(ValueError): export(db,'p',self.d/'bad')
        self.assertFalse((self.d/'bad').exists())

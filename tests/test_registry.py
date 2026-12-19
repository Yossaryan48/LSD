import tempfile,unittest,sqlite3
from pathlib import Path
from mic.registry import run
from mic.design import plan,export
from mic.design.integrity import seal

class Registry(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'test.db'; self.d=self.db.parent/'plan'
        run(self.db,'init')
        export(plan(baseline='fixture',steps=1,seeds=[1],factors={'A':[0,1]}),self.d)
    def test_repeat(self):
        seal(self.d); run(self.db,'import',self.d)
        self.assertEqual(run(self.db,'import',self.d)['inserted'],0)
        self.assertEqual(run(self.db,'verify')['experiment_jobs'],2)
    def test_legacy(self):
        with self.assertRaises(ValueError): run(self.db,'import',self.d)
        self.assertEqual(run(self.db,'import',self.d,True)['integrity'],'LEGACY_UNSEALED')
    def test_rollback(self):
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TRIGGER stop BEFORE INSERT ON experiment_jobs BEGIN SELECT RAISE(ABORT,'stop'); END")
        c.close()
        with self.assertRaises(sqlite3.IntegrityError): run(self.db,'import',self.d,True)
        self.assertEqual(run(self.db,'list'),[])

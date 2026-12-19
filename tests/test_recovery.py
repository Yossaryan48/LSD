import sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from mic import registry,recovery

class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'r'; registry.run(self.db,'init')
        with sqlite3.connect(self.db) as c:
            for t,v in [('experiments',('e','{}')),('experiment_plans',('p','e','PASS','{"jobs":1}')),('parameter_sets',('s','{}')),('economic_realizations',('r','1','1')),('jobs',('j','r','macro','d')),('experiment_jobs',('p',0,'s','1','j'))]: registry.put(c,t,*v)
        c.close(); self.call('migrate')
    def call(self,a,t=None): return recovery.run(self.db,a,'j','worker',t,'.')
    def test_retry(self):
        self.call('migrate')
        for i in range(3):
            t=self.call('claim')['token']; self.call('fail',t)
        with self.assertRaises(ValueError): self.call('claim')
        self.assertEqual(registry.run(self.db,'verify')['attempts'],3)
    def test_recover(self):
        with patch('mic.recovery.time.time',return_value=100): t=self.call('claim')['token']
        self.assertEqual(self.call('recover')['interrupted'],1)
        self.call('claim')
        with self.assertRaises(ValueError): self.call('heartbeat',t)
    def test_completed(self):
        t=self.call('claim')['token']
        with self.assertRaises(ValueError): self.call('claim')
        self.call('start',t); self.call('heartbeat',t)
        with patch('mic.recovery.check',return_value='VALIDATED'): self.assertEqual(self.call('finish',t)['status'],'COMPLETED')
        with self.assertRaises(ValueError): self.call('claim')

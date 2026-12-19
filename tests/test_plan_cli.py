import argparse, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from mic.design.__main__ import options, execute

class PlanCLI(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.dest = self.root/'out'
        self.spec = self.root/'spec.json'
        self.spec.write_text(json.dumps(dict(baseline='fixture',steps=1,seeds=[1],factors={'A':[0,1]})))
        self.p = argparse.ArgumentParser()
        options(self.p)

    def call(self,*args):
        return execute(self.p.parse_args([str(self.spec),*args]))

    def test_publish(self):
        self.assertEqual(self.call()['schema'],1)
        self.assertFalse(self.dest.exists())
        self.call('--out',str(self.dest))
        self.assertEqual({p.name for p in self.dest.iterdir()},{'manifest.json','runs.csv'})
        with self.assertRaises(FileExistsError): self.call('--out',str(self.dest))

    def test_dependencies(self):
        for flag in ('--hours','--workers','--margin','--benchmark-id'):
            with self.assertRaises(ValueError): self.call(flag,'1')

    def test_cleanup(self):
        with patch('mic.design.__main__.export',side_effect=OSError('write failed')):
            with self.assertRaises(OSError): self.call('--out',str(self.dest))
        self.assertEqual(list(self.root.iterdir()),[self.spec])

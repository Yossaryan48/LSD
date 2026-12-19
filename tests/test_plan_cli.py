import argparse, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from mic.design.__main__ import options, execute
from mic.design.integrity import inventory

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

    def verify(self,*args):
        return execute(self.p.parse_args(['--verify',str(self.dest),*args]))

    def test_publish(self):
        self.assertEqual(self.call()['schema'],1)
        self.assertFalse(self.dest.exists())
        self.call('--out',str(self.dest))
        self.assertEqual({p.name for p in self.dest.iterdir()},{'manifest.json','runs.csv','checksums.json'})
        self.assertEqual(self.verify()['rows_verified'],2)
        with self.assertRaises(FileExistsError): self.call('--out',str(self.dest))

    def test_dependencies(self):
        for flag in ('--hours','--workers','--margin','--build-id' if False else '--benchmark-id'):
            with self.assertRaises(ValueError): self.call(flag,'1')

    def test_cleanup(self):
        with patch('mic.design.__main__.export',side_effect=OSError('write failed')):
            with self.assertRaises(OSError): self.call('--out',str(self.dest))
        self.assertEqual(list(self.root.iterdir()),[self.spec])

    def test_legacy(self):
        self.call('--out',str(self.dest))
        (self.dest/'checksums.json').unlink()
        with self.assertRaises(ValueError): self.verify()
        self.assertEqual(self.verify('--allow-legacy')['artifact_integrity'],'LEGACY_UNSEALED')

    def test_corruption(self):
        self.call('--out',str(self.dest))
        f = self.dest/'runs.csv'
        header,a,b = f.read_bytes().splitlines(keepends=True)
        for data in (header+a,header+a+a,header+b+a,header+a+b+b):
            f.write_bytes(data)
            with self.assertRaises(ValueError): self.verify('--allow-legacy')
            (self.dest/'checksums.json').write_text(json.dumps(inventory(self.dest)))
            with self.assertRaisesRegex(ValueError,'CSV row'): self.verify()

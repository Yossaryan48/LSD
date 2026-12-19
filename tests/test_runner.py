import json, tempfile, unittest
from pathlib import Path
from mic.engine.runner import select, sha, inspect

class RunnerTest(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            exe=base/'a/model/lsdNW.exe'
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'fixture')
            manifest=base/'a/manifest.json'
            manifest.write_text(json.dumps(dict(status='BUILT',dry_run=False,sha256=sha(exe))))
            self.assertEqual(select(base,None)[0],exe)
            with self.assertRaises(ValueError): select(base,'unknown')
            exe.write_bytes(b'changed')
            with self.assertRaises(ValueError): select(base,'a')
            manifest.write_text('{"status":"DRY_RUN"}')
            with self.assertRaises(ValueError): select(base,None)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv'
            p.write_text('A,A\n1,2\n')
            self.assertEqual(inspect(p,1)['columns'],2)
            with self.assertRaises(ValueError): inspect(p,2)
            p.write_text('A,B\n1\n')
            with self.assertRaises(ValueError): inspect(p,1)

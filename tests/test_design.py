import csv,json,tempfile,unittest
from pathlib import Path
from mic.design import plan,rows,export

class DesignTest(unittest.TestCase):
    def test_pairs(self):
        m = plan({'B':[2,1],'A':[0,1]},[3,2],50,'fixture')
        self.assertEqual(m,plan({'A':[1,0],'B':[1,2]},[2,3],50,'fixture'))
        self.assertEqual(m['jobs'],8)
        self.assertEqual([r[2] for r in rows(m)],[2,3]*4)
        self.assertEqual(len({r[1] for r in rows(m)}),4)

    def test_invalid(self):
        for levels,seeds in [([], [1]),([1,1],[1]),([0],[2,2]),([True],[1]),([float('nan')],[1])]:
            with self.assertRaises(ValueError): plan({'A':levels},seeds,50,'fixture')

    def test_export(self):
        m = plan({'A':[0,1]},[1,2],50,'fixture')
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)/'plan'
            export(m,d)
            self.assertEqual(json.loads((d/'manifest.json').read_text()),m)
            with (d/'runs.csv').open() as f: self.assertEqual(len(list(csv.DictReader(f))),4)
            with self.assertRaises(FileExistsError): export(m,d)

import argparse,unittest
from mic.hardware.benchmark import register,choose,plan

class BenchmarkTest(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(choose({1:50,2:95,3:100}),2)
        self.assertEqual(choose({1:50,2:94,3:100}),3)

    def test_plan(self):
        p=argparse.ArgumentParser()
        register(p.add_subparsers())
        a=p.parse_args(['benchmark','baseline','--dry-run'])
        self.assertEqual(plan(a),[1001,1002,1003,1004])
        for a.workers in ([2],[1,1],[1,5],[1,3,2]):
            with self.assertRaises(ValueError): plan(a)

import unittest
from mic.validation.economic import assess,RULES

class EconomicTest(unittest.TestCase):
    def setUp(self):
        self.d={k:[0.,0.] for k in ' '.join(RULES).split()}
        for k in 'GDPnom GDPreal L L1 Ls A'.split(): self.d[k]=[1.,1.]

    def test_optional(self):
        del self.d['Tax1']
        r=assess(self.d)
        self.assertEqual(r['status'],'VALIDATED')
        self.assertEqual(r['checks']['ACC-15']['status'],'SKIPPED')

    def test_sfc(self):
        self.d['testSFC'][0]=1e-12
        self.assertEqual(assess(self.d)['status'],'INVALID')

    def test_bailout(self):
        self.d['Gbail'][0]=7
        self.d['Def'][1]=7
        r=assess(self.d)
        self.assertEqual((r['status'],r['diagnostic_status']),('VALIDATED','REVIEW'))
        self.d['Def'][1]=0
        self.assertEqual(assess(self.d)['status'],'INVALID')

    def test_missing(self):
        del self.d['Tax']
        self.assertEqual(assess(self.d)['status'],'INCOMPLETE')

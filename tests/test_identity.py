import unittest
from mic.design.identity import jobs
from mic.design import plan

class Identity(unittest.TestCase):
    def ids(self,extra=False,seeds=(1,),steps=50,profile='macro',exe='a'):
        grid = {'X.p':[0]}
        if extra: grid['X.q'] = [200]
        m = plan(grid,list(seeds),steps,'fixture',profile)
        m.update(defaults={'X.p':'3','X.q':'2e2'},binding={'config_sha256':'source'},exe_sha256=exe,profile_sha256='output')
        return [r[-2:] for r in jobs(m)]

    def test_defaults_and_extension(self):
        a,b = self.ids(True,(1,2))
        self.assertEqual(a,self.ids()[0])
        self.assertNotEqual(a[0],b[0])

    def test_profile(self):
        a,b = self.ids()[0],self.ids(profile='reference')[0]
        self.assertEqual(a[0],b[0])
        self.assertNotEqual(a[1],b[1])

    def test_build_and_steps(self):
        for other in (self.ids(exe='b'),self.ids(steps=51)):
            for x,y in zip(self.ids()[0],other[0]): self.assertNotEqual(x,y)

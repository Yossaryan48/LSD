import unittest
from mic.design.budget import estimate, check

class Budget(unittest.TestCase):
    def test_blocks(self):
        r = estimate(1440,48,193,100,8,.2)
        self.assertEqual((r['complete_seed_blocks'],r['unused_capacity']),(26,38))
        self.assertEqual(r['csv_bytes_with_margin'],172800)
        self.assertFalse(r['time_fits_reference'])

    def test_boundary(self):
        self.assertTrue(estimate(100,10,120,10,1,.2)['time_fits_reference'])
        for rate in (0,-1,float('nan')):
            with self.assertRaises(ValueError): estimate(100,10,rate,10,1,.2)

    def test_compatibility(self):
        m = dict(exe_sha256='x',steps=200,profile='macro')
        b = dict(status='COMPLETED',args=dict(dry_run=False,steps=200,profile='macro'),validated=4,planned=4,recommendation_available=True,exe_sha256='x')
        check(m,b)
        for bad in (dict(steps=500),dict(profile='reference'),dict(exe_sha256='y')):
            with self.assertRaises(ValueError): check(dict(m,**bad),b)
        with self.assertRaises(ValueError): check(m,dict(b,status='RUNNING'))

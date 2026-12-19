import sys,threading,unittest
from concurrent.futures import ThreadPoolExecutor
from mic.schedule import supervise

class Schedule(unittest.TestCase):
    def test_parallel(self):
        def worker(i): return str(supervise([sys.executable,'-c',f'print({i})'],None,threading.Event(),10))
        with ThreadPoolExecutor(2) as pool: self.assertEqual(list(pool.map(worker,[1,2])),['1','2'])
    def test_error(self):
        with self.assertRaises(ValueError): supervise([sys.executable,'-c','raise SystemExit(2)'],None,threading.Event(),10)
    def test_timeout(self):
        with self.assertRaises(TimeoutError): supervise([sys.executable,'-c','import time; time.sleep(20)'],None,threading.Event(),.2)

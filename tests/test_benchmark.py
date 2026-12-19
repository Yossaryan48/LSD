import argparse, csv, json, subprocess, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from mic.hardware import benchmark as b

class BenchmarkTest(unittest.TestCase):
    def setUp(self):
        p = argparse.ArgumentParser()
        b.register(p.add_subparsers())
        self.a = p.parse_args(['benchmark','baseline','--dry-run'])

    def test_threshold(self):
        self.assertEqual(b.choose({1:50,2:95,3:100}),2)
        self.assertEqual(b.choose({1:50,2:94,3:100}),3)

    def test_plan(self):
        self.assertEqual(b.plan(self.a),[1001,1002,1003,1004])
        for self.a.workers in ([2],[1,1],[1,5],[1,3,2]):
            with self.assertRaises(ValueError): b.plan(self.a)

    def test_limits(self):
        with patch.object(b,'psutil') as ps:
            ps.sensors_battery.return_value = NS(power_plugged=False)
            self.assertEqual(b.blocked('.',True),'BLOCKED_POWER')
            ps.sensors_battery.return_value = None
            self.assertEqual(b.blocked('.',False),'BLOCKED_POWER')
            ps.disk_usage.return_value.free = 0
            self.assertEqual(b.blocked('.',True),'BLOCKED_DISK')
            ps.virtual_memory.return_value.available = 0
            ps.disk_usage.return_value.free = 50*2**30
            self.assertEqual(b.blocked('.',True),'BLOCKED_RAM')
            ps.virtual_memory.return_value.available = 4*2**30
            self.assertIsNone(b.blocked('.',True))

    def exercise(self,mode):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.a.dry_run = False
        self.a.runs = 12
        def fake(cmd,**kw):
            if cmd[3]=='validate':
                return subprocess.CompletedProcess(cmd,int(mode=='FAILED_VALIDATION'),b'')
            if mode=='FAILED_EXECUTION': raise OSError('mock')
            seed = int(cmd[cmd.index('--seed')+1])
            d = Path(tempfile.mkdtemp(dir=root))
            m = dict(status='COMPLETED',exe_sha256='exe',seed=seed,steps_completed=50,profile='macro',wall_seconds=1,peak_rss_bytes=1,config_sha256='config',output=dict(bytes=1,sha256=d.name if mode=='FAILED_REPRODUCIBILITY' else 'same'))
            (d/'manifest.json').write_text(json.dumps(m))
            return subprocess.CompletedProcess(cmd,0,str(d).encode())
        with patch.object(b,'ROOT',root), patch.object(b,'select',return_value=(root/'model'/'exe','exe')), patch.object(b,'blocked',side_effect=[None]*16+['BLOCKED_POWER'] if mode=='INCOMPLETE_POWER' else None), patch.object(b.subprocess,'run',side_effect=fake) as proc, patch('builtins.print'):
            if mode!='INCOMPLETE_POWER': b.blocked.return_value = None
            if mode=='COMPLETED': b.run(self.a)
            else:
                with self.assertRaises(SystemExit): b.run(self.a)
        folder = next((root/'runtime/benchmarks/baseline').iterdir())
        m = json.loads((folder/'manifest.json').read_text())
        self.assertEqual(m['status'],mode)
        self.assertEqual((folder/'recommendation.json').exists(),mode=='COMPLETED')
        with (folder/'summary.csv').open() as f: last = list(csv.DictReader(f))[-1]
        for key in ('speedup','efficiency','slowdown'): self.assertEqual(bool(last[key]),mode=='COMPLETED')
        with (folder/'runs.csv').open() as f: self.assertEqual(len(list(csv.DictReader(f)))+m['not_started'],48)
        return m,proc.call_count

    def test_complete(self): self.exercise('COMPLETED')
    def test_execution(self): self.exercise('FAILED_EXECUTION')
    def test_validation(self): self.exercise('FAILED_VALIDATION')
    def test_mismatch(self): self.exercise('FAILED_REPRODUCIBILITY')
    def test_interrupted_group(self):
        m,n = self.exercise('INCOMPLETE_POWER')
        self.assertEqual((m['started'],m['validated'],m['blocked_power'],m['not_started'],m['failed'],n),(16,16,8,24,0,32))

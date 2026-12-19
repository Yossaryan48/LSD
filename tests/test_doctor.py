import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from mic.doctor import doctor, probe


class DoctorTest(unittest.TestCase):
    def test_missing_tools(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(probe(root / 'absent.exe', '--version'))
            self.assertEqual(doctor(root), 1)
            data = json.loads((root / 'runtime/doctor/doctor.json').read_text())
            self.assertEqual(data['status'], 'CHECK')
            self.assertIn('src/lsdmain.cpp', data['missing'])
            self.assertEqual(data['configs'], [])

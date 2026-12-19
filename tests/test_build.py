import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from mic.engine.build import stage


class BuildTest(unittest.TestCase):
    def test_isolation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src/a.o').touch()
            model = root / 'Example/SantAnna/K+S-labor'
            model.mkdir(parents=True)
            (model / 'lsdNW.exe').touch()
            first, second = stage(root), stage(root)
            self.assertNotEqual(first, second)
            self.assertFalse((first / 'src/a.o').exists())
            self.assertFalse((second / 'model/lsdNW.exe').exists())
            self.assertTrue((root / 'src/a.o').exists())
            self.assertIn('SRC=../src', (first / 'model/Makefile.generated').read_text(encoding='utf-8'))

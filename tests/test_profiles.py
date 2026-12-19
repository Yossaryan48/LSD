import unittest
from mic.engine.config import MODEL, LSDConfig
from mic.engine.profiles import apply

FULL = MODEL/'Ten_skills-Free_entry-Full_fin.lsd'

class ProfileTest(unittest.TestCase):
    def test_reference(self):
        for path in MODEL.glob('*.lsd'):
            c = LSDConfig.load(path)
            self.assertEqual(apply(c)['disabled'],0)
            apply(c,'reference')
            self.assertEqual(c.render(),c.raw)

    def test_macro(self):
        c = LSDConfig.load(FULL)
        c.set('Labor.phi',0.45)
        before = c.render()
        report = apply(c,'macro')
        self.assertEqual(report['saved_before'],235)
        self.assertEqual(report['saved_after'],223)
        self.assertEqual(report['disabled_by_object'],{'Worker':3,'Firm1':2,'Firm2':7})
        self.assertEqual(c.get('Labor.phi'),'0.45')
        self.assertEqual(len(before),len(c.render()))
        changes = [(a,b) for a,b in zip(before.splitlines(True),c.lines) if a!=b]
        self.assertEqual(len(changes),12)
        for a,b in changes: self.assertEqual(b,a.replace(b' s ',b' n ',1))
        self.assertTrue(any(b.startswith(b'Param: _postChg 0 n ') for a,b in changes))
        self.assertEqual(before.partition(b'DESCRIPTION')[2],c.render().partition(b'DESCRIPTION')[2])

    def test_invalid(self):
        raw = FULL.read_bytes()
        marker = b'Var: _Tu 0 s + n n'
        for replacement in [b'',marker+b'\n'+marker,marker.replace(b' s ',b' S ')]:
            c = LSDConfig(raw.replace(marker,replacement,1))
            with self.assertRaises(ValueError): apply(c,'macro')
            self.assertEqual(c.render(),c.raw)
        with self.assertRaises(ValueError): apply(LSDConfig(raw),'unknown')

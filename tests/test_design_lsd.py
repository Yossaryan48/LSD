import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from mic.design import bind, plan, rows

class BindingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        model = patch('mic.engine.config.MODEL',folder)
        model.start()
        self.addCleanup(model.stop)
        self.file = folder/'fixture.lsd'
        self.file.write_bytes(b'DATA\nObject: X\nParam: p 0 n 0 0 0 1\nVar: v 0 n 0 0 0 1\nSIM_NUM 1\nSEED 1\nMAX_STEP 50\nDESCRIPTION\nEQ_FILE\nEND_EQ_FILE\n')

    def spec(self,levels,name='X.p'):
        return plan({name:levels},[1,2],50,self.file.name,'reference')

    def test_numeric(self):
        self.assertEqual(self.spec([0,1]),self.spec([-0.0,1.0]))
        self.assertNotEqual(self.spec([1]),self.spec([1.0000000000000002]))

    def test_binding(self):
        raw = self.file.read_bytes()
        m = self.spec([0,1])
        a = bind(m)
        self.assertEqual(raw,self.file.read_bytes())
        self.assertEqual(a,bind(m))
        self.assertEqual(a['binding']['parameters_checked'],1)
        self.file.write_bytes(raw+b'\n')
        b = bind(m)
        self.assertNotEqual(a['experiment_id'],b['experiment_id'])
        self.assertNotEqual(next(rows(a))[1],next(rows(b))[1])

    def test_rejections(self):
        for name in ('SEED','X.v','X.missing','Y.p'):
            with self.assertRaises(ValueError): bind(self.spec([1],name))
        with self.assertRaises(ValueError): bind(self.spec([1,2**53+1]))
        with self.assertRaises(ValueError): bind(dict(self.spec([1]),profile='macro'))
        self.file.unlink()
        with self.assertRaises(ValueError): bind(self.spec([1]))

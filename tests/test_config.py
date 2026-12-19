import unittest, tempfile, hashlib
from pathlib import Path
from mic.engine.config import LSDConfig, MODEL

class ConfigTest(unittest.TestCase):
    raw = b'Param: p\r\nDATA\r\nObject: A C\t1\r\nParam: p 0 n + n n\t200\r\nSIM_NUM 1\r\nSEED 1\r\nMAX_STEP 500\r\nDESCRIPTION\r\nSEED 1\r\nEQ_FILE\r\n\xff\r\nEND_EQ_FILE\r\n'
    def test_edits(self):
        for key,old,new in [('A.p','200','0.4'),('A.p','200','10'),('SIM_NUM','1','2'),('SEED','1','1001'),('MAX_STEP','500','50')]:
            c=LSDConfig(self.raw)
            c.set(key,new)
            prefix = '\t' if key=='A.p' else key+' '
            self.assertEqual(c.render(),self.raw.replace((prefix+old).encode(),(prefix+new).encode(),1))
    def test_reject(self):
        for k,v in [('A.x',1),('A.p','NaN'),('A.p','inf'),('MAX_STEP',-1),('SEED',0)]:
            with self.assertRaises(ValueError): LSDConfig(self.raw).set(k,v)
        for extra in [b' 2',b'\r\nParam: p 0 n + n n 1']:
            with self.assertRaises(ValueError): LSDConfig(self.raw.replace(b'200',b'200'+extra)).set('A.p',3)
    def test_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'copy.lsd'
            c=LSDConfig(self.raw); c.save(p)
            with self.assertRaises(FileExistsError): c.save(p)
            self.assertEqual(p.read_bytes(),self.raw)
    def test_upstream(self):
        files=list(MODEL.glob('*.lsd'))
        self.assertEqual(len(files),6)
        for p in files:
            c=LSDConfig.load(p)
            self.assertEqual(c.render(),p.read_bytes())
            if p.name=='Ten_skills-Free_entry-Full_fin.lsd':
                c.set('MAX_STEP',50)
                self.assertEqual(hashlib.sha256(c.render().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')).hexdigest(),'5488ede5662c4a55a8f291d87b7207c5e3b8621483cb357d12ab2e622ff31897')

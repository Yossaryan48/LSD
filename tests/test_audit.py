import unittest
from mic.audit import scan

class AuditTest(unittest.TestCase):
    def test_scan(self):
        src = '/* EQUATION("X") */\nEQUATION("Cd")\nV("G") + VLS(ptr, "Bon", 1); // V("X")\nEQUATION_DUMMY("D","")'
        eq, dep = scan(src, 'a.h')
        self.assertEqual([r[1:] for r in eq], [(2,'EQUATION','Cd'), (4,'EQUATION_DUMMY','D')])
        self.assertEqual([r[2:] for r in dep], [('Cd','V','G'), ('Cd','VLS','Bon')])

    def test_named_updater(self):
        src = 'EQUATION_DUMMY( "_D2", "D2" )\nEQUATION("Y")\nVL("X", 1) + VS(PARENT, "Z")'
        eq, dep = scan(src, 'b.h')
        self.assertEqual([r[3] for r in eq], ['_D2', 'Y'])
        self.assertEqual([r[2:] for r in dep], [('Y','VL','X'), ('Y','VS','Z')])

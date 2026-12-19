import re
from collections import Counter

TARGETS = {(obj, 'Param:' if name == '_postChg' else 'Var:', name)
           for obj, names in [('Worker','_Tu _s _wReal'), ('Firm1','_Btau _Q1e'),
                              ('Firm2','_postChg _A2 _L2 _Q2e _f2 _s2avg _w2realAvg')]
           for name in names.split()}

def apply(c, profile='reference'):
    if profile not in ('reference','macro'):
        raise ValueError(profile)
    obj = None
    saved = 0
    edits = {}
    for i in range(c.start+1,c.index('SIM_NUM')):
        line = c.lines[i]
        parts = line.split()
        if not parts: continue
        tag = parts[0].decode()
        if tag == 'Object:': obj = parts[1].decode()
        if tag not in ('Var:','Param:','Func:'): continue
        flag = parts[3]
        saved += flag.lower() == b's'
        key = obj,tag,parts[1].decode()
        if profile == 'macro' and key in TARGETS:
            if key in edits or flag != b's': raise ValueError(str(key))
            edits[key] = i,list(re.finditer(rb'\S+',line))[3].start()
    if profile == 'macro' and edits.keys() != TARGETS:
        raise ValueError('Missing records: '+str(TARGETS-edits.keys()))
    for i,pos in edits.values():
        line = c.lines[i]
        c.lines[i] = line[:pos]+b'n'+line[pos+1:]
    return dict(saved_before=saved,saved_after=saved-len(edits),disabled=len(edits),
                disabled_by_object=Counter(k[0] for k in edits),records=list(edits))

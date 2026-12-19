import hashlib, json, math, re, tempfile
from pathlib import Path
from collections import Counter
from . import profiles

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / 'Example/SantAnna/K+S-labor'
CONTROLS = ('SIM_NUM','SEED','MAX_STEP')

class LSDConfig:
    def __init__(self, raw):
        self.raw = raw
        self.lines = raw.splitlines(True)
        rows = [line.strip() for line in self.lines]
        def unique(token):
            if rows.count(token) != 1:
                raise ValueError(token)
            return rows.index(token)
        start, end, eq, stop = map(unique, (b'DATA', b'DESCRIPTION', b'EQ_FILE', b'END_EQ_FILE'))
        self.start = start
        if not start < end < eq < stop:
            raise ValueError('Section order')
        self.fields, self.changes, self.counts = {}, {}, Counter()
        obj = None
        for i in range(start+1,end):
            parts = rows[i].split()
            if not parts: continue
            tag = parts[0].decode('ascii')
            self.counts[tag] += 1
            if tag == 'Object:':
                obj = parts[1].decode()
            elif tag == 'Param:':
                if not obj: raise ValueError('Missing object')
                key = obj+'.'+parts[1].decode()
                self.fields.setdefault(key,[]).append((i,len(parts)==8))
            elif tag in CONTROLS:
                if len(parts)!=2 or not parts[1].isdigit(): raise ValueError(tag)
                self.fields.setdefault(tag,[]).append((i,True))
        for key in CONTROLS: self.get(key)

    @classmethod
    def load(cls,path): return cls(Path(path).read_bytes())

    def index(self,key):
        hits = self.fields.get(key,[])
        if len(hits)!=1 or not hits[0][1]: raise ValueError('Missing, ambiguous or non-scalar: '+key)
        return hits[0][0]

    def get(self,key): return self.lines[self.index(key)].split()[-1].decode()

    def set(self,key,value):
        i = self.index(key)
        text = str(value)
        old = self.get(key)
        for val in (old,text):
            if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',val) or not math.isfinite(float(val)): raise ValueError(val)
        if key in CONTROLS and not (text.isdigit() and 1<=int(text)<=2147483647): raise ValueError(key)
        if key in self.changes: raise ValueError('Repeated edit: '+key)
        self.changes[key] = [old,text]
        line = self.lines[i]
        pos = len(line.rstrip())-len(old)
        self.lines[i] = line[:pos]+text.encode()+line[pos+len(old):]

    def render(self): return b''.join(self.lines)

    def save(self,path):
        with Path(path).open('xb') as f: f.write(self.render())


def register(commands):
    sub = commands.add_parser('config').add_subparsers(dest='action',required=True)
    sub.add_parser('list')
    sub.add_parser('inspect').add_argument('source')
    p = sub.add_parser('create')
    p.add_argument('source')
    p.add_argument('--profile',choices=('reference','macro'),default='reference')
    for flag,key in zip(('--simulations','--seed','--steps'),CONTROLS): p.add_argument(flag,dest=key)
    p.add_argument('--set',action='append',default=[])


def run(args):
    files = {p.name:p for p in MODEL.glob('*.lsd') if p.is_file()}
    if args.action=='list': return print(*sorted(files),sep='\n')
    if args.source not in files: raise ValueError('Unknown source')
    c = LSDConfig.load(files[args.source])
    if args.action=='create':
        for key in CONTROLS:
            if getattr(args,key) is not None: c.set(key,getattr(args,key))
        for spec in args.set:
            key,value = spec.split('=',1)
            if '.' not in key: raise ValueError('Expected Object.Parameter')
            c.set(key,value)
    profile = getattr(args,'profile','reference')
    output = profiles.apply(c,profile)
    report = dict(profile=profile,output_profile=output,source=args.source,records=c.counts,controls={k:c.get(k) for k in CONTROLS},changes=c.changes,input_sha256=hashlib.sha256(c.raw).hexdigest(),output_sha256=hashlib.sha256(c.render()).hexdigest())
    text = json.dumps(report,indent=2)
    if args.action=='create':
        base = ROOT/'runtime/configs'
        base.mkdir(parents=True,exist_ok=True)
        work = Path(tempfile.mkdtemp(dir=base))
        c.save(work/args.source)
        (work/'manifest.json').write_text(text,encoding='utf8')
        print(work)
    print(text)

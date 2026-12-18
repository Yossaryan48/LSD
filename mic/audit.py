import csv, hashlib, json, re
from pathlib import Path

TOKEN = re.compile(
    r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'
    r'\b(?:(EQUATION_DUMMY|EQUATION|VL|V)\s*\(\s*|'
    r'(VLS|VS)\s*\(\s*[^,()"]+,\s*)"([^"\n]+)"', re.S)

def scan(text, name):
    eq, dep = [], []
    current = ''
    for m in TOKEN.finditer(text):
        direct, scoped, key = m.groups()
        op = direct or scoped
        if not op:
            continue
        line = text.count('\n', 0, m.start()) + 1
        if op.startswith('EQUATION'):
            current = key
            eq.append((name, line, op, key))
        elif current:
            dep.append((name, line, current, op, key))
    return eq, dep

def audit():
    root = Path(__file__).resolve().parents[1]
    src = root / 'Example/SantAnna/K+S-labor'
    out = root / 'runtime/audit'
    if not (src / 'fun_KS.cpp').is_file():
        raise FileNotFoundError(src)
    inv, eq, dep = [], [], []
    for path in sorted(src.rglob('*')):
        if not path.is_file():
            continue
        data = path.read_bytes()
        name = path.relative_to(src).as_posix()
        inv.append((name, len(data), hashlib.sha256(data).hexdigest()))
        if path.suffix in ('.h', '.cpp'):
            a, b = scan(data.decode('utf-8', errors='replace'), name)
            eq.extend(a)
            dep.extend(b)
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for label, header, rows in [('inventory','file bytes sha256',inv), ('equations','file line macro equation',eq), ('dependencies','file line equation macro target',dep)]:
        with (out / (label + '.csv')).open('w', newline='', encoding='utf-8') as stream:
            w = csv.writer(stream)
            w.writerow(header.split())
            w.writerows(rows)
        counts[label] = len(rows)
    (out / 'summary.json').write_text(json.dumps(counts, indent=2), encoding='utf-8')
    return counts

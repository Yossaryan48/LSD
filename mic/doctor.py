import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def probe(tool, option):
    try:
        return subprocess.check_output([str(tool), option], timeout=10, text=True, errors='replace').splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


def doctor(root=None):
    root = Path(root or Path(__file__).resolve().parents[1])
    model = root / 'Example/SantAnna/K+S-labor'
    tools = root / 'gnu/bin'
    cc = tools / 'g++.exe'
    data = dict(python=platform.python_version(), venv=sys.prefix != sys.base_prefix,
                compiler=probe(cc, '--version'), target=probe(cc, '-dumpmachine'),
                make=probe(tools / 'make.exe', '--version'), logical_cpu=os.cpu_count(),
                free_disk_bytes=shutil.disk_usage(root).free,
                configs=sorted(p.name for p in model.glob('*.lsd') if p.is_file()))
    try:
        import sqlite3
        data['sqlite'] = sqlite3.sqlite_version
    except ImportError:
        data['sqlite'] = None
    try:
        import psutil
        ram = psutil.virtual_memory()
        data.update(psutil=psutil.__version__, physical_cpu=psutil.cpu_count(False),
                    ram_bytes=ram.total, available_bytes=ram.available)
    except ImportError:
        data['psutil'] = None
    required = [root / 'src' / n for n in ('lsdmain.cpp', 'system_options-windows.txt', 'makefile-NW.txt')]
    required += [model / n for n in ('fun_KS.cpp', 'model_options.txt')]
    required += [root / 'gnu/include/zlib.h', root / 'gnu/lib/libz.a', root / 'gnu/lib/libpthread.a']
    data['missing'] = [p.relative_to(root).as_posix() for p in required if not p.is_file()]
    ok = not data['missing'] and data['target'] == 'x86_64-w64-mingw32' and all(
        data[k] for k in ('venv', 'compiler', 'make', 'configs', 'sqlite', 'psutil'))
    data['status'] = 'READY' if ok else 'CHECK'
    out = root / 'runtime/doctor'
    out.mkdir(parents=True, exist_ok=True)
    report = json.dumps(data, indent=2)
    (out / 'doctor.json').write_text(report, encoding='utf-8')
    print(report)
    return 0 if ok else 1

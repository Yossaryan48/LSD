import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def stage(root):
    base = root / 'runtime/builds/baseline'
    base.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=base))
    print(work, flush=True)
    ignore = shutil.ignore_patterns('*.o', '*.gch', '*.exe')
    shutil.copytree(root / 'src', work / 'src', ignore=ignore)
    model = work / 'model'
    shutil.copytree(root / 'Example/SantAnna/K+S-labor', model, ignore=ignore)
    (model / 'Makefile.generated').write_text(
        f'LSDROOT={root.as_posix()}\nSRC=../src\n'
        'include ../src/system_options-windows.txt\n'
        'include model_options.txt\ninclude ../src/makefile-NW.txt\n', encoding='utf-8')
    return work


def build(dry_run=False):
    root = Path(__file__).resolve().parents[2]
    tools = root / 'gnu/bin'
    cc = tools / 'g++.exe'
    make = tools / 'make.exe'
    if not cc.is_file() or not make.is_file():
        raise SystemExit('Missing local tools; run mic.cmd doctor')
    work = stage(root)
    model = work / 'model'
    exe = model / 'lsdNW.exe'
    env = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH'])
    for key in ('MAKEFLAGS', 'GNUMAKEFLAGS', 'MAKEFILES', 'MFLAGS'):
        env.pop(key, None)
    cmd = [str(make), '-B', '-j2', '-f', 'Makefile.generated', 'CC=' + cc.as_posix(), 'lsdNW']
    if dry_run:
        cmd.insert(1, '-n')
    info = dict(command=cmd, dry_run=dry_run, status='FAILED')
    start = time.monotonic()
    try:
        info['compiler'] = subprocess.check_output([str(cc), '--version'], env=env, text=True, timeout=10).splitlines()[0]
        with (work / 'build.log').open('wb') as log:
            rc = subprocess.run(cmd, cwd=model, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1200).returncode
        info['make_exit'] = rc
        if rc:
            return rc
        if dry_run:
            info['status'] = 'DRY_RUN'
        else:
            if not exe.is_file() or not exe.stat().st_size:
                info['error'] = 'Missing or empty executable'
                return 1
            info.update(status='BUILT', executable='model/lsdNW.exe', sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
        return 0
    except (OSError, subprocess.SubprocessError) as exc:
        info['error'] = str(exc)
        return 1
    finally:
        info['seconds'] = round(time.monotonic() - start, 3)
        (work / 'manifest.json').write_text(json.dumps(info, indent=2), encoding='utf-8')
        print(info['status'], work / 'build.log')

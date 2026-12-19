import argparse
from .audit import audit

p = argparse.ArgumentParser(prog='mic')
p.add_argument('command', choices=['audit', 'doctor'])
if p.parse_args().command == 'audit':
    print(audit())
else:
    from .doctor import doctor
    raise SystemExit(doctor())

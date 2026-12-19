import argparse
from .audit import audit

p = argparse.ArgumentParser(prog='mic')
commands = p.add_subparsers(dest='command', required=True)
commands.add_parser('audit')
commands.add_parser('doctor')
b = commands.add_parser('build')
b.add_argument('model', choices=['baseline'])
b.add_argument('--dry-run', action='store_true')
args = p.parse_args()
if args.command == 'audit':
    print(audit())
elif args.command == 'doctor':
    from .doctor import doctor
    raise SystemExit(doctor())
else:
    from .engine.build import build
    raise SystemExit(build(args.dry_run))

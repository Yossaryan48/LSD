import argparse
from .audit import audit
from .engine import config, runner

p = argparse.ArgumentParser(prog='mic')
commands = p.add_subparsers(dest='command', required=True)
commands.add_parser('audit')
commands.add_parser('doctor')
b = commands.add_parser('build')
b.add_argument('model', choices=['baseline'])
b.add_argument('--dry-run', action='store_true')
config.register(commands)
runner.register(commands)
args = p.parse_args()
if args.command == 'audit':
    print(audit())
elif args.command == 'doctor':
    from .doctor import doctor
    raise SystemExit(doctor())
elif args.command in ('config','run'):
    try:
        (config if args.command=='config' else runner).run(args)
    except (ValueError, OSError, IndexError) as exc:
        p.error(str(exc))
else:
    from .engine.build import build
    raise SystemExit(build(args.dry_run))

import argparse
from .audit import audit
from .engine import config, runner
from .validation import economic
from .hardware import benchmark
from .design import __main__ as design
from . import registry

p = argparse.ArgumentParser(prog='mic')
commands = p.add_subparsers(dest='command', required=True)
registry.register(commands.add_parser('registry'))
commands.add_parser('audit')
commands.add_parser('doctor')
b = commands.add_parser('build')
b.add_argument('model', choices=['baseline'])
b.add_argument('--dry-run', action='store_true')
config.register(commands)
runner.register(commands)
benchmark.register(commands)
design.options(commands.add_parser('plan'))
v = commands.add_parser('validate')
v.add_argument('run_id', nargs='?')
v.add_argument('--all', action='store_true')
args = p.parse_args()
if args.command == 'registry':
    registry.main(p,args)
elif args.command == 'plan':
    design.run(p,args)
elif args.command == 'validate':
    if bool(args.run_id)==args.all: p.error('Specify run_id or --all')
    raise SystemExit(economic.run(args.run_id))
elif args.command == 'audit':
    print(audit())
elif args.command == 'doctor':
    from .doctor import doctor
    raise SystemExit(doctor())
elif args.command in ('config','run','benchmark'):
    try:
        {'config':config,'run':runner,'benchmark':benchmark}[args.command].run(args)
    except (ValueError, OSError, IndexError) as exc:
        p.error(str(exc))
else:
    from .engine.build import build
    raise SystemExit(build(args.dry_run))

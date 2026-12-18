import argparse
from .audit import audit

p = argparse.ArgumentParser()
p.add_argument('command', choices=['audit'])
p.parse_args()
print(audit())

"""Run the same T17 commands from the standalone Xưởng Dựng environment."""

import argparse

from .cli import add_parser, run

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    add_parser(parser.add_subparsers(required=True))
    raise SystemExit(run(parser.parse_args()))

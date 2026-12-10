"""CLI chính của Smart Video Factory (đặc tả mục 21). Các nhóm lệnh được thêm dần theo task T1–T12."""

from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(prog="python -m src.orchestrator", description=__doc__)


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

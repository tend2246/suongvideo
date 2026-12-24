"""CLI chính của Smart Video Factory (đặc tả mục 21). Các nhóm lệnh được thêm dần theo task T1–T12."""

from __future__ import annotations

import argparse
from collections.abc import Callable

from src.analysis import blueprint_cli
from src.assets import cli as assets_cli
from src.discovery import cli as source_cli
from src.discovery import reference_cli, trend_cli
from src.evaluation import storyboard_cli
from src.models import cli as models_cli
from src.pilot import cli as pilot_cli
from src.production import character_cli, pipeline_b_cli, review_cli
from src.production import cli as production_cli
from src.production.effects import cli as effects_cli
from src.publishing import cli as publish_cli

# Nhóm lệnh: (hàm thêm parser, hàm chạy). Thêm nhóm mới ở các task sau.
GROUPS: dict[str, tuple[Callable[[argparse._SubParsersAction[argparse.ArgumentParser]], None], Callable[..., int]]] = {
    "models": (models_cli.add_parser, models_cli.run),
    "source": (source_cli.add_parser, source_cli.run),
    "reference": (reference_cli.add_parser, reference_cli.run),
    "trend": (trend_cli.add_parser, trend_cli.run),
    "storyboard": (storyboard_cli.add_parser, storyboard_cli.run),
    "blueprint": (blueprint_cli.add_parser, blueprint_cli.run),
    "assets": (assets_cli.add_parser, assets_cli.run),
    "production": (production_cli.add_parser, production_cli.run),
    "effects": (effects_cli.add_parser, effects_cli.run),
    "character": (character_cli.add_parser, character_cli.run),
    "pipeline-b": (pipeline_b_cli.add_parser, pipeline_b_cli.run),
    "eval": (review_cli.add_eval_parser, review_cli.run_eval),
    "approval": (review_cli.add_approval_parser, review_cli.run_approval),
    "publish": (publish_cli.add_parser, publish_cli.run),
    # T12: `pipeline` đăng ký cả nhóm pilot, product, cost, channel, evolve, metrics (cùng module)
    "pipeline": (pilot_cli.add_parser, pilot_cli.run),
    "pilot": (pilot_cli.add_noop, pilot_cli.run),
    "product": (pilot_cli.add_noop, pilot_cli.run),
    "cost": (pilot_cli.add_noop, pilot_cli.run),
    "channel": (pilot_cli.add_noop, pilot_cli.run),
    "evolve": (pilot_cli.add_noop, pilot_cli.run),
    "metrics": (pilot_cli.add_noop, pilot_cli.run),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.orchestrator", description=__doc__)
    sub = parser.add_subparsers(dest="group", required=True)
    for add, _ in GROUPS.values():
        add(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _, run = GROUPS[args.group]
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""T12: nhóm lệnh của `python -m src.orchestrator` (mục 21) và `pipeline run`, `pilot report` (src/pilot/cli.py).

Mọi dữ liệu là dữ liệu giả của chạy thử (D-034). Không mạng; không gọi `--live` trong test.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from src.orchestrator import GROUPS, build_parser, main

PRODUCT = "1737346155651237176"  # K50/K51/K52 (D-019)
SPEC = Path(__file__).resolve().parents[1] / "docs" / "spec" / "tiktok_smart_video_factory_v3_6.md"


def spec_section21_groups() -> set[str]:
    """Nhóm lệnh nêu ở mục 21: dòng `python -m src.orchestrator <nhóm> ...` trong đặc tả."""
    text = SPEC.read_text(encoding="utf-8")
    return set(re.findall(r"python -m src\.orchestrator ([a-z][a-z-]*)", text))


def test_CLI_help_exits_zero() -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["--help"])
    assert exc.value.code == 0


def test_CLI_groups_cover_all_spec_section_21_groups() -> None:
    expected = {
        "pipeline", "product", "trend", "eval", "assets", "character", "blueprint", "evolve", "production",
        "metrics", "cost", "channel", "publish", "pilot", "models", "source", "reference", "storyboard",
    }  # fmt: skip
    assert expected <= set(GROUPS)
    # đối chiếu với chính đặc tả: mọi nhóm xuất hiện trong ví dụ lệnh đều có trong GROUPS
    spec_groups = spec_section21_groups()
    assert expected <= spec_groups
    assert spec_groups <= set(GROUPS), spec_groups - set(GROUPS)


def test_PILOT_01_cli_pipeline_run_then_pilot_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Mục 21 nhóm 0, PILOT-01: `pipeline run` (mặc định dry-run) thoát 0, in DỮ LIỆU GIẢ, ghi báo cáo;
    `pilot report` in lại báo cáo lần chạy gần nhất."""
    code = main(["pipeline", "run", "--product-id", PRODUCT, "--n", "2", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "DỮ LIỆU GIẢ" in out
    latest = Path((tmp_path / "latest.txt").read_text(encoding="utf-8"))
    assert latest.is_relative_to(tmp_path)
    assert (latest / "reports" / "pilot_report.md").is_file()
    assert (latest / "reports" / "pilot_report.json").is_file()
    assert (latest / "factory.db").is_file()

    code = main(["pilot", "report", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "Báo cáo pilot" in out and "DỮ LIỆU GIẢ" in out


def test_PILOT_01_pilot_report_without_run_returns_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["pilot", "report", "--out", str(tmp_path)]) == 2
    assert "Chưa có lần chạy" in capsys.readouterr().out


def test_PILOT_01_pipeline_run_without_product_returns_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["pipeline", "run"]) == 2
    assert "--product" in capsys.readouterr().out


def test_PILOT_01_pipeline_run_unknown_product_returns_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Link ngoài pilot_products.csv: dừng, không đoán đường lấy dữ liệu."""
    code = main(["pipeline", "run", "--product-id", "0000", "--out", str(tmp_path)])
    assert code == 2
    assert "Dừng" in capsys.readouterr().out


def test_PILOT_01_live_is_opt_in_only() -> None:
    """Mặc định dry-run; `--live` phải bật tường minh (test này chỉ phân tích tham số, không chạy)."""
    parser = build_parser()
    assert parser.parse_args(["pipeline", "run", "--product-id", PRODUCT]).live is False
    assert parser.parse_args(["pipeline", "run", "--product-id", PRODUCT, "--dry-run"]).live is False
    assert parser.parse_args(["pipeline", "run", "--product-id", PRODUCT, "--live"]).live is True


@pytest.mark.parametrize("argv", [["evolve", "seed"], ["metrics", "update"]])
def test_CLI_out_of_scope_groups_return_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    """Evolution ngoài phạm vi pilot; D3/D4 chờ file thật (T11): mã 2 kèm lý do, không giả lập."""
    assert main(argv) == 2
    assert "Dừng" in capsys.readouterr().out


def test_CLI_product_import_and_cost_report_use_given_db(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "x.db"
    assert main(["product", "import", "--product-id", PRODUCT, "--db", str(db)]) == 0
    assert "Đã nạp" in capsys.readouterr().out
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM products WHERE product_id = ?", (PRODUCT,)).fetchone()[0] == 1
    finally:
        conn.close()
    assert main(["cost", "report", "--db", str(db)]) == 0
    assert "model_cost_usd" in capsys.readouterr().out


def test_CLI_channel_add_writes_channel_to_given_db(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "c.db"
    code = main(
        [
            "channel", "add", "--shop", "SHOP_T", "--handle", "@kenh_thu", "--category", "990728",
            "--category-name", "Quạt tản nhiệt điện thoại", "--cart-enabled", "--db", str(db),
        ]
    )  # fmt: skip
    out = capsys.readouterr().out
    assert code == 0, out
    conn = sqlite3.connect(db)
    try:
        row = conn.execute("SELECT handle, main_category_id, cart_enabled FROM channels").fetchone()
    finally:
        conn.close()
    assert row == ("@kenh_thu", "990728", 1)

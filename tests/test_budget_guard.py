"""T9 cost guard theo ngân sách tháng (đặc tả mục 22.12, configs/budget.yaml B6; D-051).

`BudgetGuard` là callable `(task_id, model_ref, est_usd)` gắn vào `ModelGateway(cost_guard=...)`; vượt ngân sách
`monthly.model_api_usd` thì ném `PaidCallBlocked`. Chi tiêu tháng = tổng `model_calls.cost_usd` của tháng hiện tại.
Dữ liệu giả (D-034); không gọi mạng.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from src.core.db import open_db
from src.models.cli import PaidCallBlocked
from src.models.config import load_models_config
from src.models.cost_guard import BudgetGuard
from src.models.gateway import ModelGateway
from src.models.providers.fake import FakeProvider
from tests.t7_helpers import write_fake

TODAY = date(2026, 12, 11)


def budget(usd: float | None) -> dict[str, Any]:
    return {"monthly": {"model_api_usd": usd}}


def add_spend(conn: sqlite3.Connection, n: int, usd: float, created_at: str) -> None:
    conn.execute(
        "INSERT INTO model_calls (call_id, task_id, model_ref, prompt_version, input_hash, attempt, is_fallback, "
        "status, cost_usd, created_at) VALUES (?, 'L7', 'anthropic/x@none', 'v1', ?, 1, 0, 'ok', ?, ?)",
        (f"c{n}", f"h{n}", usd, created_at),
    )
    conn.commit()


@pytest.fixture
def conn() -> sqlite3.Connection:
    return open_db(":memory:")


def test_COST_01_within_budget_passes(conn: sqlite3.Connection) -> None:
    add_spend(conn, 1, 0.4, "2026-12-03 10:00:00")
    BudgetGuard(conn, budget(1.0), TODAY)("L7", "anthropic/x@none", 0.5)  # 0,4 + 0,5 = 0,9 ≤ 1,0


def test_COST_01_exceeding_budget_is_blocked(conn: sqlite3.Connection) -> None:
    add_spend(conn, 1, 0.6, "2026-12-03 10:00:00")
    with pytest.raises(PaidCallBlocked):
        BudgetGuard(conn, budget(1.0), TODAY)("L7", "anthropic/x@none", 0.5)  # 0,6 + 0,5 = 1,1 > 1,0


def test_COST_01_exactly_at_budget_is_allowed(conn: sqlite3.Connection) -> None:
    add_spend(conn, 1, 0.5, "2026-12-03 10:00:00")
    BudgetGuard(conn, budget(1.0), TODAY)("L7", "anthropic/x@none", 0.5)  # 0,5 + 0,5 = 1,0 ≤ 1,0


def test_COST_01_only_current_month_counts(conn: sqlite3.Connection) -> None:
    add_spend(conn, 1, 5.0, "2026-11-30 23:00:00")  # tháng trước
    add_spend(conn, 2, 0.2, "2026-12-01 00:30:00")
    BudgetGuard(conn, budget(1.0), TODAY)("L7", "anthropic/x@none", 0.5)  # 0,2 + 0,5 = 0,7 ≤ 1,0


def test_COST_01_zero_budget_blocks_paid_but_not_free_calls(conn: sqlite3.Connection) -> None:
    guard = BudgetGuard(conn, budget(0), TODAY)
    with pytest.raises(PaidCallBlocked):
        guard("L7", "anthropic/x@none", 0.000001)
    guard("L7", "fake/fake@none", 0.0)  # est_usd == 0 luôn qua


def test_COST_01_null_budget_blocks_and_mentions_b6(conn: sqlite3.Connection) -> None:
    with pytest.raises(PaidCallBlocked) as exc:
        BudgetGuard(conn, budget(None), TODAY)("L7", "anthropic/x@none", 0.01)
    assert "B6" in str(exc.value)


def test_COST_01_default_today_is_current_date(conn: sqlite3.Connection) -> None:
    """Không truyền `today` thì dùng ngày hiện tại: lệnh gọi 0 USD qua được với ngân sách 0."""
    BudgetGuard(conn, budget(0))("L7", "fake/fake@none", 0.0)


# ---------------------------------------------------------------- nối vào gateway


def paid_gateway(fake_cfg: dict[str, Any], conn: sqlite3.Connection, guard: BudgetGuard) -> ModelGateway:
    fake_cfg["models"]["fake_text"]["price_usd_per_mtok"] = {"in": 10.0, "out": 10.0}  # có đơn giá → tính là trả phí
    fake_cfg["tasks"]["L7"]["prompt"] = None
    write_fake(fake_cfg, "L7", "default", [{"slots": [{"slot_id": 1, "voiceover_vi": "xin chào các bạn"}]}])
    fake = FakeProvider(Path(fake_cfg["providers"]["fake"]["fixtures_dir"]))
    return ModelGateway(load_models_config(fake_cfg), conn, providers={"fake": fake}, cost_guard=guard)


def test_COST_01_gateway_blocks_paid_call_when_budget_is_zero(
    fake_cfg: dict[str, Any], conn: sqlite3.Connection
) -> None:
    from src.production.writer import L7Output

    gw = paid_gateway(fake_cfg, conn, BudgetGuard(conn, budget(0), TODAY))
    with pytest.raises(PaidCallBlocked):
        gw.json("L7", L7Output, {"x": 1})
    assert conn.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == 0  # chưa gọi provider


def test_COST_01_gateway_allows_paid_call_within_budget(fake_cfg: dict[str, Any], conn: sqlite3.Connection) -> None:
    from src.production.writer import L7Output

    gw = paid_gateway(fake_cfg, conn, BudgetGuard(conn, budget(100.0), TODAY))
    res = gw.json("L7", L7Output, {"x": 1})
    assert res.status == "ok" and res.output is not None

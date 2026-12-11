"""Cost guard cho model API theo ngân sách tháng (đặc tả mục 22.12; configs/budget.yaml B6; D-051).

`BudgetGuard` là callable `(task_id, model_ref, est_usd)` gắn vào `ModelGateway(cost_guard=...)`. Chi tiêu tháng =
tổng `model_calls.cost_usd` của tháng hiện tại. Ngân sách `null` (chưa điền B6) hoặc vượt → ném `PaidCallBlocked`.
Lệnh gọi `est_usd == 0` (model local) luôn qua.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from src.models.cli import PaidCallBlocked


class BudgetGuard:
    def __init__(self, conn: sqlite3.Connection, budget_cfg: dict[str, Any], today: date | None = None) -> None:
        self.conn = conn
        self.limit = budget_cfg["monthly"].get("model_api_usd")
        self.today = today or date.today()

    def month_spend(self) -> float:
        prefix = f"{self.today.year:04d}-{self.today.month:02d}"
        row = self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM model_calls WHERE strftime('%Y-%m', created_at) = ?", (prefix,)
        ).fetchone()
        return float(row[0])

    def __call__(self, task_id: str, model_ref: str, est_usd: float) -> None:
        if est_usd <= 0:
            return
        if self.limit is None:
            raise PaidCallBlocked(f"{task_id}: {model_ref} trả phí nhưng chưa điền ngân sách model_api_usd (B6)")
        spent = self.month_spend()
        if spent + est_usd > float(self.limit) + 1e-12:
            raise PaidCallBlocked(
                f"{task_id}: {model_ref} ước tính {est_usd:.6f} USD, đã dùng {spent:.6f}/{float(self.limit):g} USD "
                "trong tháng (configs/budget.yaml monthly.model_api_usd)"
            )

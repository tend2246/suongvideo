"""Cost guard cho credit FastMoss (mục 22.8, 22.9, 22.12; TREND-05).

Ước tính trước khi gọi, chặn khi vượt trần một lần chạy hoặc 110% ngân sách ngày,
ghi nhận credit từng lệnh và đối soát với số dư nguồn (số dư cập nhật trễ ≈ 1 lệnh, G3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


class CreditLimitExceeded(RuntimeError):
    """Ước tính credit vượt trần; lệnh không được gọi."""


def daily_budget(
    credit_goi_con_lai: float, credit_nap_con_lai: float, so_ngay_con_lai: int, reserve_pct: float
) -> float:
    """Mục 22.12: (gói còn lại + nạp còn lại − dự phòng) / số ngày còn lại."""
    if so_ngay_con_lai <= 0:
        raise ValueError("so_ngay_con_lai phải > 0")
    tong = credit_goi_con_lai + credit_nap_con_lai
    return (tong - tong * reserve_pct / 100.0) / so_ngay_con_lai


class CreditLedger:
    """Sổ credit của một lần chạy."""

    def __init__(self, fastmoss_cfg: dict[str, Any], budget_cfg: dict[str, Any]) -> None:
        self.cfg = fastmoss_cfg
        self.rules: dict[str, Any] = dict(budget_cfg.get("rules") or {})
        self.entries: list[dict[str, Any]] = []

    # ------------------------------------------------------------ ước tính

    def credit_of(self, tool_key: str) -> int:
        tools = self.cfg.get("tools") or {}
        if tool_key not in tools:
            raise KeyError(f"tool {tool_key!r} không có trong fastmoss_mcp.tools")
        return int(tools[tool_key]["credit"])

    def estimate(self, tool_keys: list[str]) -> int:
        return sum(self.credit_of(k) for k in tool_keys)

    def check(self, estimate: int, daily_budget: float | None = None) -> None:
        """Chặn khi ước tính > max_credits_per_run hoặc > over_budget_pct% × ngân sách ngày."""
        cap = self.cfg.get("max_credits_per_run")
        if cap is not None and estimate > int(cap):
            raise CreditLimitExceeded(f"ước tính {estimate} credit > max_credits_per_run {cap}")
        if daily_budget is not None:
            pct = float(self.rules["over_budget_pct"])
            limit = daily_budget * pct / 100.0
            if estimate > limit:
                raise CreditLimitExceeded(
                    f"ước tính {estimate} credit > {pct:g}% ngân sách ngày ({limit:.2f}); hạ cấp run theo mục 22.12"
                )

    # ------------------------------------------------------------ ghi nhận

    def record(self, tool_key: str, args: dict[str, Any], empty: bool, failed: bool = False) -> int:
        """Ghi một lệnh đã gọi; lệnh rỗng 0 credit khi zero_result_free (mục 22.8; còn chờ xác minh G3).

        Lệnh lỗi ghi đủ credit của tool (thận trọng; đối soát số dư sẽ chỉ ra nếu nguồn không trừ).
        """
        free = empty and not failed and bool(self.cfg["zero_result_free"])
        credit = 0 if free else self.credit_of(tool_key)
        self.entries.append(
            {
                "tool_key": tool_key,
                "args": dict(args),
                "empty": empty,
                "failed": failed,
                "credit": credit,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
        )
        return credit

    @property
    def total(self) -> int:
        return sum(int(e["credit"]) for e in self.entries)

    def reconcile(self, balance_before: float, balance_after: float) -> dict[str, Any]:
        """So credit ghi nhận với số dư nguồn bị trừ; lệch ≤ reconcile_tolerance (mặc định 2) là đạt."""
        observed = balance_before - balance_after
        diff = observed - self.total
        tol = float(self.rules.get("reconcile_tolerance", 2))
        return {
            "recorded": self.total,
            "observed": observed,
            "diff": diff,
            "tolerance": tol,
            "ok": abs(diff) <= tol,
        }

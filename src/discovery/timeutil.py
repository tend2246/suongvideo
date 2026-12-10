"""Chuyển đổi thời gian dùng chung cho discovery (UTC)."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now_iso(now: datetime | None = None) -> str:
    t = (now or datetime.now(UTC)).astimezone(UTC)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    """'2026-12-10T08:00:00Z' hoặc ISO có múi giờ → datetime UTC."""
    t = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.astimezone(UTC)


def epoch_to_iso(v: int | None) -> str | None:
    if v is None:
        return None
    return datetime.fromtimestamp(int(v), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

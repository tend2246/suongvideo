"""T10: lệnh CLI `publish ...` (đặc tả mục 17, 21; PUB-01..04, D-049).

Mã thoát: 0 thành công; 2 dừng vì thiếu điều kiện, bị từ chối hoặc bị chặn; 1 lỗi khác; không in traceback.
`publish enqueue` cần embedder: `--fake-responses DIR` (provider fake cho E1; test thay `ModelGateway.embed` bằng
embedder giả), `--live` (E1 cục bộ, không chạy trong test); không có cả hai thì dừng, không ghi gì.
Người đăng lấy từ configs/team.yaml thật (id `dung`, vai reviewer và operator). Dữ liệu giả (D-034).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.core.db import open_db
from src.models.gateway import ModelGateway
from tests.t10_helpers import (
    VID,
    FakeEmbedder,
    channel_dict,
    channels_data,
    insert_item,
    make_run,
    seed_t10,
    source_texts,
)
from tests.test_reference_analyzer import run_cli


@pytest.fixture(autouse=True)
def _no_real_model(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("test CLI không được gọi model thật")

    for name in ("json", "text", "transcribe", "embed"):
        monkeypatch.setattr(ModelGateway, name, boom)
    monkeypatch.setattr("src.models.secrets.REPO_ROOT", tmp_path / "no_repo")  # không đọc .env thật


def use_fake_embed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thay E1 của gateway bằng embedder giả (túi từ); provider fake thật chỉ băm văn bản nên không dùng được để so."""
    emb = FakeEmbedder()
    monkeypatch.setattr(ModelGateway, "embed", lambda self, texts, task_id="E1": emb(texts))


def out_of(capsys: pytest.CaptureFixture[str]) -> str:
    cap = capsys.readouterr()
    text = cap.out + cap.err
    assert "Traceback" not in text
    return text


def make_db(tmp_path: Path) -> Path:
    db = tmp_path / "factory.db"
    seed_t10(tmp_path, db_path=db, channels=[channel_dict("CH01"), channel_dict("CH02")]).close()
    return db


def rows(db: Path, sql: str, *args: Any) -> list[sqlite3.Row]:
    conn = open_db(db)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def with_conn(db: Path) -> sqlite3.Connection:
    return open_db(db)


# ---------------------------------------------------------------- publish channels


def test_PUB_01_cli_channels_import_and_list(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """`publish channels import --file` nạp kênh hợp lệ, báo kênh bị bỏ qua kèm lý do; `list` liệt kê kênh đã nạp."""
    db = tmp_path / "factory.db"
    open_db(db).close()
    f = tmp_path / "channels.yaml"
    f.write_text(
        yaml.safe_dump(channels_data(channel_dict("CH_GOOD"), channel_dict("CH_BAD", handle="@")), allow_unicode=True),
        encoding="utf-8",
    )

    assert run_cli(["publish", "channels", "import", "--file", str(f), "--db", str(db)]) == 0
    text = out_of(capsys)
    assert "CH_GOOD" in text and "CH_BAD" in text and "empty_handle" in text
    assert [r["channel_id"] for r in rows(db, "SELECT channel_id FROM channels")] == ["CH_GOOD"]

    assert run_cli(["publish", "channels", "list", "--db", str(db)]) == 0
    listing = out_of(capsys)
    assert "CH_GOOD" in listing and "@ch_good_test" in listing


# ---------------------------------------------------------------- publish enqueue


def test_PUB_03_cli_enqueue_without_embedder_option_stops_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Không có --live lẫn --fake-responses: in hướng dẫn, thoát 2, không ghi publish_items."""
    db = make_db(tmp_path)
    c = with_conn(db)
    make_run(c, tmp_path, "V_CLI_NOOPT")
    c.close()

    rc = run_cli(["publish", "enqueue", "--variant-code", "V_CLI_NOOPT", "--channel-id", "CH01", "--db", str(db)])

    assert rc == 2
    text = out_of(capsys)
    assert "--live" in text and "--fake-responses" in text
    assert rows(db, "SELECT COUNT(*) AS n FROM publish_items")[0]["n"] == 0


def test_PUB_02_cli_enqueue_with_fake_responses_queues_clean_video(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_fake_embed(monkeypatch)
    db = make_db(tmp_path)
    c = with_conn(db)
    make_run(c, tmp_path, "V_CLI_OK")
    c.close()
    fake_dir = tmp_path / "fake_responses"
    fake_dir.mkdir()

    args = ["publish", "enqueue", "--variant-code", "V_CLI_OK", "--channel-id", "CH01", "--db", str(db)]
    assert run_cli([*args, "--fake-responses", str(fake_dir)]) == 0
    out_of(capsys)
    (row,) = rows(db, "SELECT status, channel_id FROM publish_items")
    assert (row["status"], row["channel_id"]) == ("queued", "CH01")


def test_REF_05_cli_enqueue_copied_text_is_blocked_with_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_fake_embed(monkeypatch)
    db = make_db(tmp_path)
    c = with_conn(db)
    make_run(c, tmp_path, "V_CLI_COPY", texts=source_texts())
    c.close()
    fake_dir = tmp_path / "fake_responses"
    fake_dir.mkdir()

    args = ["publish", "enqueue", "--variant-code", "V_CLI_COPY", "--channel-id", "CH01", "--db", str(db)]
    assert run_cli([*args, "--fake-responses", str(fake_dir)]) == 2
    text = out_of(capsys)
    assert "source_text_similar" in text
    (row,) = rows(db, "SELECT status, block_reason FROM publish_items")
    assert (row["status"], row["block_reason"]) == ("blocked_duplicate", "source_text_similar")


def test_APPR_01_cli_enqueue_unapproved_video_is_refused_with_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    use_fake_embed(monkeypatch)
    db = make_db(tmp_path)
    c = with_conn(db)
    make_run(c, tmp_path, "V_CLI_NOAPPR", approved_by=None)
    c.close()
    fake_dir = tmp_path / "fake_responses"
    fake_dir.mkdir()

    args = ["publish", "enqueue", "--variant-code", "V_CLI_NOAPPR", "--channel-id", "CH01", "--db", str(db)]
    assert run_cli([*args, "--fake-responses", str(fake_dir)]) == 2
    assert "not_approved" in out_of(capsys)
    assert rows(db, "SELECT COUNT(*) AS n FROM publish_items")[0]["n"] == 0


# ---------------------------------------------------------------- publish queue, schedule, package


def test_PUB_02_cli_queue_lists_and_filters_by_channel(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    c = with_conn(db)
    insert_item(c, tmp_path, "V_CLI_Q1", "CH01", source="src_1")
    insert_item(c, tmp_path, "V_CLI_Q2", "CH02", source="src_2")
    c.close()

    assert run_cli(["publish", "queue", "--db", str(db)]) == 0
    both = out_of(capsys)
    assert "pub_V_CLI_Q1" in both and "pub_V_CLI_Q2" in both

    assert run_cli(["publish", "queue", "--channel-id", "CH01", "--db", str(db)]) == 0
    only = out_of(capsys)
    assert "pub_V_CLI_Q1" in only and "pub_V_CLI_Q2" not in only


def test_PUB_02_cli_schedule_assigns_times(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    c = with_conn(db)
    insert_item(c, tmp_path, "V_CLI_S1", "CH01", source="src_1")
    insert_item(c, tmp_path, "V_CLI_S2", "CH01", source="src_2", created_at="2026-12-10 10:05:00")
    c.close()

    assert run_cli(["publish", "schedule", "--channel-id", "CH01", "--start", "2026-12-12", "--db", str(db)]) == 0
    out_of(capsys)
    got = [r["scheduled_at"] for r in rows(db, "SELECT scheduled_at FROM publish_items ORDER BY scheduled_at")]
    assert all(g and g.startswith("2026-12-1") for g in got) and len(set(got)) == 2


def test_PUB_02_cli_package_writes_json_and_video(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    c = with_conn(db)
    pid = insert_item(c, tmp_path, "V_CLI_PKG", files=True)
    c.close()
    out = tmp_path / "gui_dang"

    assert run_cli(["publish", "package", "--publish-id", pid, "--out-dir", str(out), "--db", str(db)]) == 0
    out_of(capsys)
    data = json.loads((out / f"publish_{pid}.json").read_text(encoding="utf-8"))
    assert data["publish_id"] == pid and data["status"] == "queued" and data["video_file"] == "final.mp4"
    assert (out / "final.mp4").is_file()


def test_PUB_02_cli_package_unknown_publish_id_fails_without_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    rc = run_cli(
        ["publish", "package", "--publish-id", "pub_khong_co", "--out-dir", str(tmp_path / "o"), "--db", str(db)]
    )
    assert rc != 0
    out_of(capsys)


# ---------------------------------------------------------------- publish mark-posted, fail, withdraw, trace


def status_of(db: Path, pid: str) -> sqlite3.Row:
    (row,) = rows(db, "SELECT * FROM publish_items WHERE publish_id = ?", pid)
    return row


def test_PUB_04_cli_mark_posted_then_trace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    c = with_conn(db)
    pid = insert_item(c, tmp_path, "V_CLI_POST")
    c.close()

    args = ["publish", "mark-posted", "--publish-id", pid, "--tiktok-video-id", "tt_cli_1", "--posted-by", "dung"]
    assert run_cli([*args, "--db", str(db)]) == 0
    out_of(capsys)
    row = status_of(db, pid)
    assert (row["status"], row["tiktok_video_id"], row["posted_by"]) == ("posted", "tt_cli_1", "dung")

    assert run_cli(["publish", "trace", "--tiktok-video-id", "tt_cli_1", "--db", str(db)]) == 0
    text = out_of(capsys)
    assert "g_V_CLI_POST" in text and VID in text and pid in text


def test_PUB_04_cli_mark_posted_rejects_non_operator(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Người không có vai operator hoặc poster (phong trong configs/team.yaml) không ghi nhận đăng được."""
    db = make_db(tmp_path)
    c = with_conn(db)
    pid = insert_item(c, tmp_path, "V_CLI_WHO")
    c.close()

    args = ["publish", "mark-posted", "--publish-id", pid, "--tiktok-video-id", "tt_who", "--posted-by", "phong"]
    assert run_cli([*args, "--db", str(db)]) != 0
    out_of(capsys)
    assert status_of(db, pid)["status"] == "queued"


def test_D_049_cli_mark_posted_requires_ai_label_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """D-049: video bắt buộc nhãn AI chỉ ghi `posted` khi có --aigc-label-applied."""
    db = make_db(tmp_path)
    c = with_conn(db)
    pid = insert_item(c, tmp_path, "V_CLI_AI", aigc=1)
    c.close()
    args = ["publish", "mark-posted", "--publish-id", pid, "--tiktok-video-id", "tt_ai", "--posted-by", "dung"]

    assert run_cli([*args, "--db", str(db)]) == 2
    assert "aigc_label_missing" in out_of(capsys)
    assert status_of(db, pid)["status"] == "queued"

    assert run_cli([*args, "--aigc-label-applied", "--db", str(db)]) == 0
    out_of(capsys)
    row = status_of(db, pid)
    assert row["status"] == "posted" and row["aigc_label_confirmed"] == 1


def test_PUB_04_cli_fail_and_withdraw(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    c = with_conn(db)
    p_fail = insert_item(c, tmp_path, "V_CLI_FAIL", source="src_f")
    p_wd = insert_item(c, tmp_path, "V_CLI_WD", source="src_w")
    c.close()

    assert run_cli(["publish", "fail", "--publish-id", p_fail, "--note", "app lỗi", "--db", str(db)]) == 0
    assert run_cli(["publish", "withdraw", "--publish-id", p_wd, "--note", "gỡ bài", "--db", str(db)]) == 0
    out_of(capsys)
    assert (status_of(db, p_fail)["status"], status_of(db, p_fail)["block_reason"]) == ("failed", "app lỗi")
    assert (status_of(db, p_wd)["status"], status_of(db, p_wd)["block_reason"]) == ("withdrawn", "gỡ bài")


def test_PUB_04_cli_trace_unknown_id_is_not_a_crash(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = make_db(tmp_path)
    rc = run_cli(["publish", "trace", "--tiktok-video-id", "tt_khong_co", "--db", str(db)])
    assert rc in (0, 2)
    out_of(capsys)

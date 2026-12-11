"""T10: kiểm tra trùng lặp trước khi đăng (đặc tả mục 17.6; PUB-03, REF-05; D-014, D-054).

Chặn khi: asset `reference_only` (chặn cứng); lời giống video gốc >= 0,85 (embedding E1); khung hình trùng mã băm
với video gốc (Hamming <= 4); lời và pHash cùng giống video đã đăng của mình; > 2 video cùng video gốc trên một kênh
trong 7 ngày. Thiếu dữ liệu để so thì `unverified` (cũng chặn). Báo cáo không chứa lời thoại hay mã băm của video gốc.

Dữ liệu giả (D-034): embedder giả (túi từ hoặc véc-tơ tính tay), video lavfi trong tmp_path; pHash tính bằng chính
`FfmpegMediaTools.phash`. Khoảng cách Hamming giữa hai loại video lavfi khác nhau đo thực tế >= 22; cùng nguồn mã hóa
lại (crf khác) cho Hamming <= 4 (có assert điều kiện đầu vào trong từng test).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from src.analysis.media_tools import hamming
from src.publishing.duplicate import DuplicateReport, check_duplicates, edit_plan_texts
from tests.t10_helpers import (
    BODY_TXT,
    CTA_TXT,
    HOOK_TXT,
    NOW,
    PHASHES,
    SEGMENTS,
    VID,
    BrokenEmbedder,
    FakeEmbedder,
    add_reference_clip,
    channel_dict,
    cosine,
    insert_item,
    iso,
    make_run,
    media_tools,
    pub_cfg,
    seed_t10,
    set_source,
    source_texts,
    video_phashes,
)


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return seed_t10(tmp_path, channels=[channel_dict("CH01"), channel_dict("CH02")])


def check(
    conn: sqlite3.Connection,
    run: dict[str, Any],
    variant: str,
    *,
    embedder: Any = "default",
    cfg: dict[str, Any] | None = None,
    channel_id: str = "CH01",
) -> DuplicateReport:
    emb = FakeEmbedder() if embedder == "default" else embedder
    return check_duplicates(
        conn,
        variant_code=variant,
        channel_id=channel_id,
        video_path=run["video"],
        edit_plan=run["edit_plan"],
        embedder=emb,
        media=media_tools(),
        cfg=cfg or pub_cfg(),
        now=NOW,
    )


def phashes_of(run: dict[str, Any], tmp_path: Path) -> list[dict[str, Any]]:
    return video_phashes(run["video"], tmp_path / "frames_of_source")


# ---------------------------------------------------------------- sạch và dữ liệu báo cáo


def test_PUB_03_edit_plan_texts_keeps_voiceover_without_empty(tmp_path: Path, conn: sqlite3.Connection) -> None:
    run = make_run(conn, tmp_path, "V_TXT", texts=[HOOK_TXT, "", CTA_TXT], files=False)
    assert edit_plan_texts(run["edit_plan"]) == [HOOK_TXT, CTA_TXT]


def test_PUB_03_clean_video_is_not_blocked_and_records_fingerprint(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Video mới khác hẳn video gốc: status clean, không lý do, có dấu vân tay (lời + pHash) để so lần sau."""
    run = make_run(conn, tmp_path, "V_CLEAN")
    rep = check(conn, run, "V_CLEAN")

    assert isinstance(rep, DuplicateReport)
    assert rep.status == "clean" and rep.reasons == [] and rep.blocked is False
    assert rep.evolution_hint is None
    fp = rep.checks["fingerprint"]
    assert fp["lines"] == [HOOK_TXT, BODY_TXT, CTA_TXT]
    assert len(fp["phashes"]) >= 1 and all(len(h) == 16 and int(h, 16) >= 0 for h in fp["phashes"])


def test_PUB_03_report_json_never_contains_source_text_or_hashes(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.6 và quy tắc bất biến: báo cáo lưu DB không chứa lời thoại gốc hay mã băm khung hình của video gốc,
    kể cả khi bị chặn vì chính hai thứ đó (lời mới khác chuỗi nhưng cosine 0,9; pHash chặn nhờ nới ngưỡng)."""
    set_source(conn, segments=[{"start": 0.0, "end": 2.0, "text": "câu gốc bí mật"}], phashes=PHASHES)
    table = {"câu gốc bí mật": [1.0, 0.0], "câu mới gần": [0.9, (1 - 0.9**2) ** 0.5]}
    run = make_run(conn, tmp_path, "V_LEAK", texts=["câu mới gần"])
    wide = pub_cfg()
    wide["duplicate"]["phash_hamming_max"] = 64
    rep = check(conn, run, "V_LEAK", embedder=FakeEmbedder(table), cfg=wide)

    assert set(rep.reasons) == {"source_text_similar", "source_frame_hash"}
    text = rep.to_json()
    json.loads(text)
    assert "câu gốc bí mật" not in text
    assert "transcript" not in text
    for ph in PHASHES:
        assert ph["phash"] not in text


# ---------------------------------------------------------------- asset reference_only


def test_REF_05_reference_only_asset_is_hard_block(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.6 dòng 1: có bất kỳ asset `reference_only` nào là chặn cứng."""
    clip = add_reference_clip(conn, tmp_path, rights="reference_only", rel_path="assets/ref.mp4")
    run = make_run(conn, tmp_path, "V_REFONLY", last_clip=clip)
    rep = check(conn, run, "V_REFONLY")

    assert rep.status == "blocked" and rep.blocked is True
    assert rep.reasons == ["reference_only_asset"]
    assert rep.evolution_hint == "mutation_L2_or_higher"


def test_REF_05_asset_inside_reference_cache_is_blocked_even_if_marked_owned(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """File trong data/reference_cache/ không bao giờ vào edit plan, dù cột quyền ghi gì."""
    clip = add_reference_clip(conn, tmp_path, rights="owned", rel_path="data/reference_cache/7691/clip.mp4")
    run = make_run(conn, tmp_path, "V_CACHE", last_clip=clip)
    assert check(conn, run, "V_CACHE").reasons == ["reference_only_asset"]


# ---------------------------------------------------------------- lời thoại so với video gốc


def test_REF_05_text_copied_from_source_is_blocked(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Lời mới trùng lời thoại gốc (cosine = 1 >= 0,85): chặn; video khác hẳn nên chỉ có lý do về lời."""
    run = make_run(conn, tmp_path, "V_COPY", texts=source_texts())
    rep = check(conn, run, "V_COPY")

    assert rep.reasons == ["source_text_similar"]
    assert rep.status == "blocked" and rep.evolution_hint == "mutation_L2_or_higher"


def test_REF_05_text_similarity_threshold_is_read_from_config(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Cùng cặp lời (cosine túi từ giữa câu hook mới và câu đầu lời gốc ≈ 0,59): sạch ở ngưỡng 0,85, chặn ở 0,5."""
    run = make_run(conn, tmp_path, "V_THR", texts=[HOOK_TXT])
    emb = FakeEmbedder()
    v_new, v_src = emb([HOOK_TXT, SEGMENTS[0]["text"]])
    # Tính tay: chung 7 điểm từ trên (norm 3,32 và 3,61) → cos = 7 / (sqrt(11) * sqrt(13)) ≈ 0,585
    assert 0.5 < cosine(v_new, v_src) < 0.85

    assert check(conn, run, "V_THR").reasons == []
    loose = pub_cfg()
    loose["duplicate"]["text_similarity_max"] = 0.5
    assert check(conn, run, "V_THR", cfg=loose).reasons == ["source_text_similar"]


def test_REF_05_text_similarity_uses_cosine_around_threshold(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Véc-tơ cho sẵn: cosine 0,9 (>= 0,85) bị chặn; cosine 0,8 (< 0,85) qua."""
    set_source(conn, segments=[{"start": 0.0, "end": 2.0, "text": "câu gốc"}], phashes=PHASHES)
    high = [0.9, (1 - 0.9**2) ** 0.5]  # cos([1,0], high) = 0,9
    low = [0.8, (1 - 0.8**2) ** 0.5]  # cos([1,0], low) = 0,8
    table = {"câu gốc": [1.0, 0.0], "câu gần": high, "câu xa": low}
    r_high = make_run(conn, tmp_path, "V_HIGH", texts=["câu gần"], files=True)
    r_low = make_run(conn, tmp_path, "V_LOW", texts=["câu xa"], files=True)

    assert check(conn, r_high, "V_HIGH", embedder=FakeEmbedder(table)).reasons == ["source_text_similar"]
    assert check(conn, r_low, "V_LOW", embedder=FakeEmbedder(table)).reasons == []


def test_REF_05_source_caption_is_also_compared_when_no_transcript(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """transcript_texts gồm cả caption của video gốc: chỉ có caption vẫn đủ để so (không phải thiếu dữ liệu)."""
    set_source(conn, segments=None, phashes=PHASHES)
    conn.execute("UPDATE discovered_videos SET caption = ? WHERE video_id = ?", ("quạt tản nhiệt sò lạnh", VID))
    run = make_run(conn, tmp_path, "V_CAP", texts=["quạt tản nhiệt sò lạnh"])
    assert check(conn, run, "V_CAP").reasons == ["source_text_similar"]


# ---------------------------------------------------------------- pHash so với video gốc


def test_REF_05_frame_with_same_hash_as_source_is_blocked(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Mục 17.6 dòng 3, D-014: khung hình của video mới có pHash trùng khung của video gốc (Hamming 0) → chặn."""
    run = make_run(conn, tmp_path, "V_SAMEFRAME")
    set_source(conn, segments=SEGMENTS, phashes=phashes_of(run, tmp_path))
    rep = check(conn, run, "V_SAMEFRAME")

    assert rep.reasons == ["source_frame_hash"]
    assert rep.status == "blocked"


def test_REF_05_reencoded_copy_of_source_video_is_blocked(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Cùng hình nguồn nhưng mã hóa lại (crf 38): pHash lệch <= 4 nên vẫn bị chặn (không lọt bằng nén lại)."""
    source = make_run(conn, tmp_path, "V_ORIG", kind="testsrc2", files=True)
    copy = make_run(conn, tmp_path, "V_RECODE", kind="testsrc2", crf=38)
    src_hashes = phashes_of(source, tmp_path)
    new_hashes = video_phashes(copy["video"], tmp_path / "f_copy")
    assert min(hamming(a["phash"], b["phash"]) for a in src_hashes for b in new_hashes) <= 4  # điều kiện đầu vào

    set_source(conn, segments=SEGMENTS, phashes=src_hashes)
    assert check(conn, copy, "V_RECODE").reasons == ["source_frame_hash"]


def test_REF_05_visually_different_video_passes_frame_check(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Video lavfi khác hẳn (Hamming rất lớn) không bị coi là trùng khung."""
    source = make_run(conn, tmp_path, "V_SRCVID", kind="testsrc2", files=True)
    new = make_run(conn, tmp_path, "V_OTHERVID", kind="rgbtestsrc")
    src_hashes = phashes_of(source, tmp_path)
    new_hashes = video_phashes(new["video"], tmp_path / "f_new")
    assert min(hamming(a["phash"], b["phash"]) for a in src_hashes for b in new_hashes) > 8  # điều kiện đầu vào

    set_source(conn, segments=SEGMENTS, phashes=src_hashes)
    assert check(conn, new, "V_OTHERVID").status == "clean"


def test_REF_05_hamming_threshold_is_read_from_config(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Ngưỡng Hamming đọc từ config: nới lên 64 (mọi cặp đều "trùng") thì pHash giả cũng bị chặn."""
    run = make_run(conn, tmp_path, "V_HAMCFG")
    assert check(conn, run, "V_HAMCFG").status == "clean"
    wide = pub_cfg()
    wide["duplicate"]["phash_hamming_max"] = 64
    assert check(conn, run, "V_HAMCFG", cfg=wide).reasons == ["source_frame_hash"]


# ---------------------------------------------------------------- thiếu dữ liệu để so → unverified (cũng chặn)


def test_REF_05_source_without_text_is_unverified_and_blocks(tmp_path: Path, conn: sqlite3.Connection) -> None:
    set_source(conn, segments=None, phashes=PHASHES)
    run = make_run(conn, tmp_path, "V_NOTEXT")
    rep = check(conn, run, "V_NOTEXT")

    assert rep.reasons == ["source_text_missing"]
    assert rep.status == "unverified" and rep.blocked is True


def test_REF_05_source_without_frame_hashes_is_unverified_and_blocks(tmp_path: Path, conn: sqlite3.Connection) -> None:
    set_source(conn, segments=SEGMENTS, phashes=None)
    run = make_run(conn, tmp_path, "V_NOFRAME")
    rep = check(conn, run, "V_NOFRAME")

    assert rep.reasons == ["source_frames_missing"]
    assert rep.status == "unverified" and rep.blocked is True


@pytest.mark.parametrize("embedder", [None, BrokenEmbedder()], ids=["none", "raises"])
def test_REF_05_embedder_unavailable_is_unverified(tmp_path: Path, conn: sqlite3.Connection, embedder: Any) -> None:
    """Không có embedder hoặc embedder lỗi: không bỏ qua phép so lời, báo embedder_unavailable và chặn."""
    run = make_run(conn, tmp_path, "V_NOEMB")
    rep = check(conn, run, "V_NOEMB", embedder=embedder)

    assert rep.reasons == ["embedder_unavailable"]
    assert rep.status == "unverified" and rep.blocked is True


def test_REF_05_real_block_outranks_missing_data(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Có lý do chặn thật (reference_only) kèm thiếu dữ liệu: status là blocked, không phải unverified."""
    set_source(conn, segments=SEGMENTS, phashes=None)
    clip = add_reference_clip(conn, tmp_path, rights="reference_only", rel_path="assets/ref2.mp4")
    run = make_run(conn, tmp_path, "V_MIX", last_clip=clip)
    rep = check(conn, run, "V_MIX")

    assert rep.status == "blocked"
    assert {"reference_only_asset", "source_frames_missing"} <= set(rep.reasons)


# ---------------------------------------------------------------- so với video đã đăng của mình


def post_with_fingerprint(conn: sqlite3.Connection, tmp_path: Path, variant: str, **run_kw: Any) -> dict[str, Any]:
    """Tạo video đã đăng (status posted) với dấu vân tay do chính check_duplicates tính ra."""
    run = make_run(conn, tmp_path, variant, **run_kw)
    fp = check(conn, run, variant).checks["fingerprint"]
    insert_item(
        conn, tmp_path, f"{variant}_item", status="posted", fingerprint=fp, tiktok_video_id=f"tt_{variant}",
        posted_at=iso(NOW - timedelta(days=1)), source=None,
    )  # fmt: skip
    return run


def test_PUB_03_same_text_and_same_picture_as_own_posted_video_is_blocked(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """Mục 17.6 dòng 4: lời giống >= 0,85 VÀ pHash trung bình <= 8 so với video đã đăng cùng sản phẩm → chặn."""
    post_with_fingerprint(conn, tmp_path, "V_POSTED", kind="smptebars")
    again = make_run(conn, tmp_path, "V_AGAIN", kind="smptebars")
    rep = check(conn, again, "V_AGAIN")

    assert rep.reasons == ["own_video_similar"]
    assert rep.status == "blocked"


def test_PUB_03_own_check_needs_both_text_and_picture(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Chỉ giống lời (hình khác hẳn) hoặc chỉ giống hình (lời khác hẳn) thì không chặn."""
    post_with_fingerprint(conn, tmp_path, "V_POSTED2", kind="smptebars")
    same_text_other_picture = make_run(conn, tmp_path, "V_T_ONLY", kind="rgbtestsrc")
    other_text_same_picture = make_run(
        conn, tmp_path, "V_P_ONLY", kind="smptebars", texts=["Mẫu mới hoàn toàn", "Khác xa bản đã đăng"]
    )

    assert check(conn, same_text_other_picture, "V_T_ONLY").reasons == []
    assert check(conn, other_text_same_picture, "V_P_ONLY").reasons == []


def test_PUB_03_only_posted_items_count_as_own_videos(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Video mới chỉ so với video đã đăng (posted); mục còn trong hàng chờ chưa tính."""
    run_a = make_run(conn, tmp_path, "V_QUEUED_A", kind="smptebars")
    fp = check(conn, run_a, "V_QUEUED_A").checks["fingerprint"]
    insert_item(conn, tmp_path, "V_QUEUED_ITEM", status="queued", fingerprint=fp, source=None)
    again = make_run(conn, tmp_path, "V_QUEUED_B", kind="smptebars")

    assert check(conn, again, "V_QUEUED_B").reasons == []


# ---------------------------------------------------------------- cùng kênh, cùng video gốc


def queued_from_source(
    conn: sqlite3.Connection,
    tmp_path: Path,
    n: int,
    *,
    channel_id: str = "CH01",
    status: str = "queued",
    days_ago: int = 2,
) -> None:
    for i in range(n):
        insert_item(
            conn, tmp_path, f"V_SRC_{channel_id}_{status}_{days_ago}_{i}", channel_id, status=status, source=VID,
            item_created_at=iso(NOW - timedelta(days=days_ago, minutes=i)),
        )  # fmt: skip


def test_PUB_03_more_than_two_videos_from_same_source_on_channel_is_blocked(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    """Mục 17.6 dòng 5: trên một kênh, nhiều hơn 2 video từ cùng video gốc trong 7 ngày → chặn."""
    queued_from_source(conn, tmp_path, 3)
    run = make_run(conn, tmp_path, "V_LIMIT")
    rep = check(conn, run, "V_LIMIT")

    assert rep.reasons == ["same_source_channel_limit"]
    assert rep.status == "blocked"


def test_PUB_03_one_existing_video_from_same_source_is_fine(tmp_path: Path, conn: sqlite3.Connection) -> None:
    queued_from_source(conn, tmp_path, 1)
    assert check(conn, make_run(conn, tmp_path, "V_ONE"), "V_ONE").reasons == []


def test_PUB_03_posted_items_count_toward_source_limit(tmp_path: Path, conn: sqlite3.Connection) -> None:
    queued_from_source(conn, tmp_path, 3, status="posted")
    # video đã đăng giả không có fingerprint nên phép so video mình là chưa kiểm chứng (fail-closed, D-054)
    reasons = check(conn, make_run(conn, tmp_path, "V_POSTLIM"), "V_POSTLIM").reasons
    assert "same_source_channel_limit" in reasons


def test_PUB_03_old_other_channel_and_dead_items_do_not_count(tmp_path: Path, conn: sqlite3.Connection) -> None:
    """Chỉ tính cùng kênh, trong 7 ngày, trạng thái queued|posted (không tính blocked_duplicate, failed, withdrawn)."""
    queued_from_source(conn, tmp_path, 3, days_ago=10)  # quá 7 ngày
    queued_from_source(conn, tmp_path, 3, channel_id="CH02")  # kênh khác
    for dead in ("blocked_duplicate", "failed", "withdrawn"):
        queued_from_source(conn, tmp_path, 3, status=dead)
    run = make_run(conn, tmp_path, "V_NOLIM")

    assert check(conn, run, "V_NOLIM").reasons == []


def test_PUB_03_source_limit_is_read_from_config(tmp_path: Path, conn: sqlite3.Connection) -> None:
    queued_from_source(conn, tmp_path, 3)
    run = make_run(conn, tmp_path, "V_CFGLIM")
    relaxed = pub_cfg()
    relaxed["duplicate"]["same_source_per_channel"] = {"max": 5, "days": 7}
    assert check(conn, run, "V_CFGLIM", cfg=relaxed).reasons == []
    shorter = pub_cfg()
    shorter["duplicate"]["same_source_per_channel"] = {"max": 2, "days": 1}  # mục cũ 2 ngày nằm ngoài cửa sổ
    assert check(conn, run, "V_CFGLIM", cfg=shorter).reasons == []

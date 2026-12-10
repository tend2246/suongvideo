"""J5 chỉ số (mục 5.6, 6.4), RANK-01 (một lần đo), J3 gom cụm reup (mục 5.7), TREND-02 (mục 6.10, 24).

Dữ liệu thật: data/input/pilot_videos_fastmoss.csv. now = 2026-12-10T12:00Z (epoch 1796904000).
pHash, lời thoại, sound_id trong test J3/TREND-02 là dữ liệu dựng để kiểm logic gom cụm (CSV thật chưa có các
trường này vì lấy từ D7 ở bước sau).
"""

from __future__ import annotations

import copy
import importlib
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
VIDEOS_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"
TARGET_PID = "1737346155651237176"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
NOW_EPOCH = 1796904000
OBSERVED_AT = "2026-12-10T12:00:00Z"
DAY = 86400

# Ba video thật của K50 (dòng 1–3 CSV)
V1 = "7691614911352343815"  # published_at 1790845980
V2 = "7710975887725825300"  # published_at 1795354500
V3 = "7691607546951421191"  # published_at 1790844000 → sớm nhất trong ba video

PH_A = ["ffffffffffffffff", "0f0f0f0f0f0f0f0f", "00000000ffffffff"]
PH_FAR = ["0000000000000000", "f0f0f0f0f0f0f0f0", "ffffffff00000000"]  # mỗi khung khác PH_A 64/64/64 bit
TRANSCRIPT = "lời thoại dựng cho test gom cụm"


def _mod(name: str) -> ModuleType:
    return importlib.import_module(name)


def _cfg() -> dict[str, Any]:
    return _mod("src.discovery.scoring_config").load_trend_scoring()


def _pairs() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return _mod("src.discovery.collector").load_pilot_videos(VIDEOS_CSV, TARGET_PID, OBSERVED_AT)


def _by_id() -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    return {rec["video_id"]: (rec, snap) for rec, snap in _pairs()}


def _exact_sim(a: str, b: str) -> float:
    """Độ giống lời thoại giả: giống hệt → 1,0; khác → 0,0."""
    return 1.0 if a == b else 0.0


def _metrics(snaps: list[dict[str, Any]], posted_at: int | None, followers: int | None = None) -> dict[str, Any]:
    return _mod("src.discovery.metrics").compute_metrics(
        snaps, posted_at=posted_at, now=NOW, followers=followers, cfg_trend=_cfg()
    )


# ------------------------------------------------------------------ J5 + RANK-01 (mục 6.4)


def test_RANK_01_single_snapshot_average_velocity_real_video() -> None:
    """RANK-01, mục 6.4: một lần đo → vel_G = GMV_W / tuổi_ngày, conf_flag single_snapshot, n_lan_do 1.

    Video 7691614911352343815 (CSV dòng 1): gmv 181819133, units 1419, views 2600000, comments 109, shares 603,
    published_at 1790845980. Tuổi = (1796904000 − 1790845980) / 86400 = 70,11597222 ngày.
    - vel_G = 181819133 / 70,11597222 = 2593120,0444
    - vel_V = 2600000 / 70,11597222 = 37081,4226
    - vel_U = 1419 / 70,11597222 = 20,2379
    - GPM = 1000 × 181819133 / 2600000 = 69930,4358
    - eng: saves None → None (không coi saves = 0); reach: followers None → None
    - ad_share = ad_gmv / gmv = 181819133 / 181819133 = 1,0 (is_ad 1, D-023)
    """
    rec, snap = _by_id()[V1]
    m = _metrics([snap], rec["posted_at"])
    assert m["conf_flag"] == "single_snapshot"
    assert m["n_lan_do"] == 1
    assert m["vel_G"] == pytest.approx(2593120.044370933)
    assert m["vel_V"] == pytest.approx(37081.422643041784)
    assert m["vel_U"] == pytest.approx(20.23789951172165)
    assert m["vel_O"] is None  # Q-001: orders null
    assert m["acc_G"] is None
    assert m["acc_V"] is None
    assert m["GPM"] == pytest.approx(69930.43576923077)
    assert m["eng"] is None
    assert m["reach"] is None
    assert m["ad_share"] == pytest.approx(1.0)
    for key in ("vel_O", "acc_G", "acc_V", "eng", "reach"):
        assert key in m["missing"]
    assert "vel_G" not in m["missing"]
    assert "GPM" not in m["missing"]


ORGANIC = "7712849451362028852"  # is_ad 0, gmv 305584


def _label(m: dict[str, Any], info: dict[str, Any] | None, ad_flag: bool | None, trend_pct: float | None = None) -> str:
    return str(
        _mod("src.discovery.metrics").label_trend(m, info, ad_flag=ad_flag, cfg_trend=_cfg(), trend_pct=trend_pct)
    )


def test_RANK_01_single_snapshot_label_only_watch() -> None:
    """RANK-01, mục 6.4, 6.6, D-024: video một lần đo không bao giờ nhận RISING/WINNER/COOLING;
    WATCH chỉ khi TrendScore top 20% (trend_pct ≥ 0,8, J6); chưa có trend_pct → NONE.
    Video tự nhiên 7712849451362028852 (is_ad 0, ad_share 0) để không rơi vào PAID_DRIVEN."""
    rec, snap = _by_id()[ORGANIC]
    m = _metrics([snap], rec["posted_at"])
    assert m["conf_flag"] == "single_snapshot"
    assert _label(m, None, False) == "NONE"
    assert _label(m, None, False, trend_pct=0.79) == "NONE"
    assert _label(m, None, False, trend_pct=0.8) == "WATCH"
    original = {"is_original": True, "trend_label": None, "cluster_id": "c1", "bao_hoa": False}
    assert _label(m, original, False, trend_pct=0.95) == "WATCH"


def test_RANK_01_paid_driven_above_watch() -> None:
    """Mục 6.6 (xét từ trên xuống), D-024: ad_flag true → PAID_DRIVEN, kể cả khi một lần đo và top 20%."""
    rec, snap = _by_id()[V1]  # is_ad 1, ad_share 1,0
    m = _metrics([snap], rec["posted_at"])
    assert _label(m, None, True, trend_pct=0.95) == "PAID_DRIVEN"
    # ad_flag thiếu nhưng ad_share ≥ 0,5 → vẫn PAID_DRIVEN
    assert _label(m, None, None) == "PAID_DRIVEN"


def test_RANK_01_all_pilot_videos_labels() -> None:
    """RANK-01 trên 100 video thật (D-024, chưa có TrendScore): 100 single_snapshot;
    87 video is_ad = 1 → PAID_DRIVEN, 13 video tự nhiên → NONE; không video nào RISING/WINNER/COOLING/WATCH."""
    labels = []
    for rec, snap in _pairs():
        m = _metrics([snap], rec["posted_at"])
        assert m["conf_flag"] == "single_snapshot"
        labels.append(_label(m, None, rec["is_ad"]))
    assert labels.count("PAID_DRIVEN") == 87
    assert labels.count("NONE") == 13


def test_RANK_01_repost_label_overrides_watch() -> None:
    """Mục 5.7: bản không gốc của cụm reup nhận REPOST, kể cả khi chỉ có một lần đo."""
    rec, snap = _by_id()[V1]
    m = _metrics([snap], rec["posted_at"])
    info = {"cluster_id": "c1", "is_original": False, "trend_label": "REPOST", "bao_hoa": False}
    assert _label(m, info, True) == "REPOST"


def test_J5_zero_gmv_video() -> None:
    """Mục 6.4: video 7684318107594280212 (gmv 0, units 0, views 20, published_at 1789144738).
    Tuổi = (1796904000 − 1789144738) / 86400 = 89,80627315 ngày.
    - vel_G = 0 / 89,806 = 0,0 (gmv 0 là số liệu có thật, không None)
    - GPM = 1000 × 0 / 20 = 0,0
    - vel_V = 20 / 89,80627315 = 0,22270159
    - ad_share: gmv 0 → None (không chia cho 0)
    """
    rec, snap = _by_id()["7684318107594280212"]
    m = _metrics([snap], rec["posted_at"])
    assert m["vel_G"] == 0.0
    assert m["GPM"] == 0.0
    assert m["vel_V"] == pytest.approx(0.22270159198129924)
    assert m["ad_share"] is None


def test_J5_gpm_none_when_views_missing_or_zero() -> None:
    """Mục 6.4, quy tắc không nội suy: views 0 hoặc None → GPM None."""
    rec, snap = _by_id()[V1]
    for views in (0, None):
        s = copy.deepcopy(snap)
        s["views"] = views
        m = _metrics([s], rec["posted_at"])
        assert m["GPM"] is None
        assert "GPM" in m["missing"]


def test_J5_eng_and_reach_when_available() -> None:
    """Mục 6.4: eng = (shares + comments + saves) / views; reach = views / max(followers, 1000).

    Video 7691614911352343815: shares 603, comments 109; saves dựng 88 → eng = (603 + 109 + 88) / 2600000
    = 800 / 2600000 = 0,000307692.
    - followers 28000 → reach = 2600000 / 28000 = 92,857142857
    - followers 500 → reach = 2600000 / max(500, 1000) = 2600
    """
    rec, snap = _by_id()[V1]
    s = copy.deepcopy(snap)
    s["saves"] = 88
    m = _metrics([s], rec["posted_at"], followers=28000)
    assert m["eng"] == pytest.approx(800 / 2600000)
    assert m["reach"] == pytest.approx(2600000 / 28000)
    m2 = _metrics([s], rec["posted_at"], followers=500)
    assert m2["reach"] == pytest.approx(2600.0)


def test_J5_ad_share_organic_zero() -> None:
    """D-016, D-023: video tự nhiên 7712849451362028852 (is_ad 0, gmv 305584) → ad_gmv 0 → ad_share 0,0."""
    rec, snap = _by_id()["7712849451362028852"]
    m = _metrics([snap], rec["posted_at"])
    assert m["ad_share"] == 0.0


def test_J5_two_snapshots_velocity_not_single() -> None:
    """Mục 5.6, 6.4: hai lần đo khác nhau → vel_G = ΔGMV / Δt, conf_flag không phải single_snapshot,
    nhãn không phải WATCH do một lần đo (J6/J7 ngoài phạm vi T3 → NONE).

    Lần đo dựng: 2026-12-09T12:00Z gmv 100000, views 1000; 2026-12-10T12:00Z gmv 160000, views 1600.
    Δt = 1 ngày → vel_G = 60000, vel_V = 600. ad_gmv dựng = 0 (tự nhiên) để không rơi vào PAID_DRIVEN.
    """
    rec, snap = _by_id()[V1]
    s1 = copy.deepcopy(snap)
    s1.update(observed_at="2026-12-09T12:00:00Z", gmv=100000, views=1000, ad_gmv=0)
    s2 = copy.deepcopy(snap)
    s2.update(observed_at="2026-12-10T12:00:00Z", gmv=160000, views=1600, ad_gmv=0)
    m = _metrics([s1, s2], rec["posted_at"])
    assert m["n_lan_do"] == 2
    assert m["conf_flag"] is None
    assert m["vel_G"] == pytest.approx(60000.0)
    assert m["vel_V"] == pytest.approx(600.0)
    assert _label(m, None, False) == "NONE"


def test_J5_age_unknown_velocity_none() -> None:
    """Mục 6.4, không nội suy: một lần đo và posted_at None → không có tuổi → vel_G, vel_V None."""
    _, snap = _by_id()[V1]
    m = _metrics([snap], None)
    assert m["vel_G"] is None
    assert m["vel_V"] is None
    assert m["conf_flag"] == "single_snapshot"


# ------------------------------------------------------------------ J3 gom cụm reup (mục 5.7)


def _reup_records(ids: list[str], **extra: Any) -> list[dict[str, Any]]:
    by = _by_id()
    out = []
    for vid in ids:
        rec = copy.deepcopy(by[vid][0])
        rec.update(extra)
        out.append(rec)
    return out


def _cluster(records: list[dict[str, Any]]) -> dict[str, Any]:
    return _mod("src.discovery.deduplicator").cluster_reup(records, _cfg(), similarity=_exact_sim)


def test_TREND_02_reup_cluster_keeps_original() -> None:
    """TREND-02, mục 5.7: 3 video thật cùng sản phẩm K50, thêm pHash giống hệt (Hamming 0 ≤ 8) và lời thoại
    giống hệt (1,0 ≥ 0,8) → thỏa 2 điều kiện → 1 cụm. Bản gốc = posted_at sớm nhất = 7691607546951421191
    (1790844000 < 1790845980 < 1795354500); 2 bản còn lại REPOST; cụm cách nhau > 7 ngày → bao_hoa False."""
    res = _cluster(_reup_records([V1, V2, V3], frame_phashes=PH_A, transcript=TRANSCRIPT))
    assert len(res["clusters"]) == 1
    cl = res["clusters"][0]
    assert set(cl["video_ids"]) == {V1, V2, V3}
    assert cl["original_id"] == V3
    assert cl["bao_hoa"] is False
    bv = res["by_video"]
    assert bv[V3]["is_original"] is True
    assert bv[V3]["trend_label"] is None
    for vid in (V1, V2):
        assert bv[vid]["is_original"] is False
        assert bv[vid]["trend_label"] == "REPOST"
        assert bv[vid]["cluster_id"] == bv[V3]["cluster_id"]


def test_TREND_02_top_trend_has_no_repost() -> None:
    """TREND-02, mục 6.10: sau gom cụm, build_top_trend không chứa video REPOST; bản gốc vẫn có mặt."""
    tl = _mod("src.discovery.trend_labeler")
    by = _by_id()
    res = _cluster(_reup_records([V1, V2, V3], frame_phashes=PH_A, transcript=TRANSCRIPT))
    videos = []
    for vid in (V1, V2, V3, "7703587829573635334"):
        info = res["by_video"].get(vid)
        label = info["trend_label"] if info and info["trend_label"] else "WINNER"  # nhãn dựng cho bản gốc
        videos.append(
            {
                "video_id": vid,
                "observed_at": OBSERVED_AT,
                "source": "fastmoss_mcp",
                "relevance_class": "direct_match",
                "trend_label": label,
                "kept": True,
                "gmv": by[vid][1]["gmv"],
            }
        )
    top = tl.build_top_trend(videos, 20)
    ids = [v["video_id"] for v in top]
    assert all(v["trend_label"] != "REPOST" for v in top)
    assert V3 in ids
    assert V1 not in ids
    assert V2 not in ids
    shortlist = tl.build_product_shortlist(videos, 10)
    assert all(v["trend_label"] != "REPOST" for v in shortlist)


def test_J3_single_condition_not_clustered() -> None:
    """Mục 5.7: chỉ có pHash giống (1 điều kiện), không lời thoại, không sound_id → không gom (cần ≥ 2)."""
    res = _cluster(_reup_records([V1, V3], frame_phashes=PH_A, transcript=None, sound_id=None))
    assert len(res["clusters"]) == 2
    assert all(len(c["video_ids"]) == 1 for c in res["clusters"])
    assert res["by_video"][V1]["is_original"] is True
    assert res["by_video"][V3]["is_original"] is True
    assert res["by_video"][V1]["trend_label"] is None


def test_J3_phash_threshold_from_config() -> None:
    """Mục 5.7, j3_reup.phash_mean_hamming_max = 8: lệch 3 bit mỗi khung (≤ 8) thỏa; lệch 9 bit (> 8) không.

    fffffffffffffff8 so với ffffffffffffffff: 8 = 1000 → khác 3 bit. fffffffffffffe00: e00 so với fff → 1 + 8 = 9 bit.
    Kèm lời thoại giống hệt để đủ 2 điều kiện khi pHash đạt."""
    near, far = _reup_records([V1, V3], transcript=TRANSCRIPT)
    near["frame_phashes"] = ["ffffffffffffffff"]
    far["frame_phashes"] = ["fffffffffffffff8"]
    assert len(_cluster([near, far])["clusters"]) == 1
    far["frame_phashes"] = ["fffffffffffffe00"]
    assert len(_cluster([near, far])["clusters"]) == 2


def test_J3_phash_with_timestamps_format() -> None:
    """Mục 5.7: frame_phashes dạng [{t, phash}] (định dạng T2b) cũng dùng được."""
    a, b = _reup_records([V1, V3], transcript=TRANSCRIPT)
    a["frame_phashes"] = [{"t": float(i), "phash": h} for i, h in enumerate(PH_A)]
    b["frame_phashes"] = [{"t": float(i), "phash": h} for i, h in enumerate(PH_A)]
    assert len(_cluster([a, b])["clusters"]) == 1


def test_J3_same_sound_and_duration_condition() -> None:
    """Mục 5.7: cùng nhạc và |Δ độ dài| ≤ 1 giây là một điều kiện; kèm pHash giống → cụm.
    Δ độ dài 2 giây → điều kiện nhạc không thỏa → chỉ còn pHash → không cụm."""
    a, b = _reup_records([V1, V3], frame_phashes=PH_A, transcript=None, sound_id="S1")
    a["duration_sec"], b["duration_sec"] = 61.0, 61.5
    assert len(_cluster([a, b])["clusters"]) == 1
    b["duration_sec"] = 63.0
    assert len(_cluster([a, b])["clusters"]) == 2


def test_J3_far_phash_not_clustered() -> None:
    """Mục 5.7: pHash xa (Hamming 64) + lời thoại giống = 1 điều kiện → không cụm."""
    a, b = _reup_records([V1, V3], transcript=TRANSCRIPT)
    a["frame_phashes"], b["frame_phashes"] = PH_A, PH_FAR
    assert len(_cluster([a, b])["clusters"]) == 2


def test_J3_requires_same_product_or_category() -> None:
    """Mục 5.7: khác sản phẩm và khác danh mục cấp 3 → không gom dù đủ điều kiện;
    khác sản phẩm nhưng cùng category_id → gom."""
    by = _by_id()
    a = copy.deepcopy(by[V1][0])  # K50
    b = copy.deepcopy(by["7712849451362028852"][0])  # sản phẩm 1735193489607722441
    for r in (a, b):
        r.update(frame_phashes=PH_A, transcript=TRANSCRIPT)
    a["category_id"], b["category_id"] = "601937", "990728"
    assert len(_cluster([a, b])["clusters"]) == 2
    a["category_id"] = b["category_id"] = "990728"
    assert len(_cluster([a, b])["clusters"]) == 1


def test_J3_saturation_five_copies_within_7_days() -> None:
    """Mục 5.7, j3_reup.saturation_min_copies = 5, saturation_window_days = 7: 5 bản đăng cách nhau 1 ngày
    (trong 4 ngày) → bao_hoa True cho cả cụm; 4 bản → False. posted_at dựng từ 1790844000 + i × 86400."""
    ids = [V1, V2, V3, "7703587829573635334", "7695759219332599061"]
    recs = _reup_records(ids, frame_phashes=PH_A, transcript=TRANSCRIPT)
    for i, r in enumerate(recs):
        r["posted_at"] = 1790844000 + i * DAY
    res = _cluster(recs)
    assert len(res["clusters"]) == 1
    assert res["clusters"][0]["bao_hoa"] is True
    assert res["clusters"][0]["original_id"] == V1
    assert all(res["by_video"][v]["bao_hoa"] is True for v in ids)
    res4 = _cluster(recs[:4])
    assert res4["clusters"][0]["bao_hoa"] is False


def test_J3_real_pilot_data_no_clusters() -> None:
    """Mục 5.7 trên 100 video thật: chưa có pHash, lời thoại, sound_id → không điều kiện nào tính được
    (không đoán) → 100 cụm đơn, 0 REPOST."""
    recs = [rec for rec, _ in _pairs()]
    res = _mod("src.discovery.deduplicator").cluster_reup(recs, _cfg())
    assert len(res["clusters"]) == 100
    assert all(v["is_original"] is True for v in res["by_video"].values())
    assert sum(1 for v in res["by_video"].values() if v["trend_label"] == "REPOST") == 0


# ------------------------------------------------------------------ Top Trend pilot (mục 6.10)


def _tv(vid: str, cls: str, gmv: int, label: str = "WATCH", kept: bool = True) -> dict[str, Any]:
    return {
        "video_id": vid,
        "observed_at": OBSERVED_AT,
        "source": "fastmoss_mcp",
        "relevance_class": cls,
        "trend_label": label,
        "kept": kept,
        "gmv": gmv,
    }


def test_J7_product_shortlist_order_direct_before_equivalent() -> None:
    """Mục 6.7 chế độ A biến thể pilot, 6.10 bước 1–3, D-024: loại video trượt J4, irrelevant, REPOST;
    direct_match trước equivalent_match; trong nhóm xếp gmv giảm dần; xac_nhan = false;
    reason chứa relevance_class và nhãn."""
    tl = _mod("src.discovery.trend_labeler")
    videos = [
        _tv("E1", "equivalent_match", 900),
        _tv("D1", "direct_match", 100),
        _tv("D2", "direct_match", 300),
        _tv("E2", "equivalent_match", 500),
        _tv("X1", "irrelevant", 10_000),
        _tv("F1", "direct_match", 10_000, kept=False),
        _tv("R1", "direct_match", 5_000, label="REPOST"),
    ]
    top = tl.build_product_shortlist(videos, 10)
    assert [v["video_id"] for v in top] == ["D2", "D1", "E1", "E2"]
    assert all(v["xac_nhan"] is False for v in top)
    assert "direct_match" in top[0]["reason"]
    assert "WATCH" in top[0]["reason"]
    assert "equivalent_match" in top[2]["reason"]
    # TREND-01: Top Trend chỉ RISING ∪ WINNER → video WATCH một lần đo không vào
    assert tl.build_top_trend(videos, 20) == []


def test_J7_lists_limit_n() -> None:
    """Mục 6.7: danh sách theo sản phẩm K = 10 (config), Top Trend K = 20; trả tối đa n phần tử."""
    tl = _mod("src.discovery.trend_labeler")
    videos = [_tv(f"D{i}", "direct_match", i, label="WINNER") for i in range(30)]
    assert len(tl.build_top_trend(videos, 20)) == 20
    assert len(tl.build_product_shortlist(videos, 10)) == 10
    assert len(tl.build_product_shortlist(videos, n=5)) == 5

"""Dữ liệu dùng chung cho test T4 (J8a, storyboard, REF-06; đặc tả mục 7.3, 5.8, 8.1, 11.9, 24).

Video: video_id/metadata THẬT từ data/input/pilot_videos_fastmoss.csv (FastMoss D1, sản phẩm K50/K51/K52),
nạp bằng load_pilot_videos + upsert_video.

Lời thoại, cảnh V3, phản hồi L2, ghi chú người vận hành: DỮ LIỆU GIẢ (D-025) – dựng trong test,
không đặt vào tests/fixtures/storyboard/ hay tests/golden/L2/. Bản D2 thật chép vào đó sau khi Dũng duyệt.
"""

from __future__ import annotations

import copy
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from src.discovery.collector import load_pilot_videos
from src.discovery.deduplicator import upsert_video

ROOT = Path(__file__).resolve().parents[1]
PILOT_CSV = ROOT / "data" / "input" / "pilot_videos_fastmoss.csv"
PILOT_PRODUCT = "1737346155651237176"  # K50/K51/K52 (D-019)
VID = "7691614911352343815"  # rank 1 GMV 90 ngày, 61 giây (CSV thật)
VID2 = "7703587829573635334"  # rank 4, 49 giây (CSV thật)
SCHEMA_VERSION = "j8a-v1"

# ---------------------------------------------------------------- lời thoại nguồn – dữ liệu giả (D-025)
# Ba đoạn có mốc giây như đầu ra S1 của T2b (discovered_videos.transcript_text = JSON list segment).
SEGMENTS: list[dict[str, Any]] = [
    {"start": 0.0, "end": 3.2, "text": "trời nóng chơi game điện thoại nóng ran cả tay luôn"},
    {"start": 3.2, "end": 9.0, "text": "gắn con sò lạnh này vào là mát lạnh chỉ sau vài giây thôi"},
    {"start": 9.0, "end": 15.0, "text": "bấm vào giỏ hàng bên dưới để mua ngay nha mọi người"},
]
# Lời thoại không có mốc giây (S1 trả chữ trơn) – dữ liệu giả (D-025)
SEGMENTS_NO_TS: list[dict[str, Any]] = [{"text": s["text"]} for s in SEGMENTS]

# Mã băm khung hình (pHash) – dữ liệu giả (D-025); 4 khung hình đại diện
PHASHES: list[dict[str, Any]] = [
    {"t": 0.0, "phash": "c3a1f0e2d4b59687"},
    {"t": 5.0, "phash": "9f8e7d6c5b4a3921"},
    {"t": 10.0, "phash": "0a1b2c3d4e5f6071"},
    {"t": 15.0, "phash": "ffee00119988aa77"},
]

# ---------------------------------------------------------------- phân tích Pass 2–3 – dữ liệu giả (D-025)
# Cấu trúc như analysis_json của T2b (reference_analyzer): 4 khung hình thuộc 3 cảnh.
# asl_giay = do_dai_giay / so_canh = 61 / 3 = 20.333 (làm tròn 3 chữ số như _asl của T2b).
V3_SCENES: list[dict[str, Any]] = [
    {
        "index": 0,
        "mo_ta": "Cận cảnh tay cầm điện thoại đang chơi game",
        "loai_canh": "can",
        "san_pham_xuat_hien": False,
        "visual_hook": True,
    },
    {
        "index": 1,
        "mo_ta": "Gắn thiết bị tản nhiệt vào lưng máy",
        "loai_canh": "can",
        "san_pham_xuat_hien": True,
        "visual_hook": False,
    },
    {
        "index": 2,
        "mo_ta": "Màn hình hiện nhiệt độ giảm",
        "loai_canh": "man_hinh",
        "san_pham_xuat_hien": True,
        "visual_hook": False,
    },
]
ANALYSIS: dict[str, Any] = {
    "pass": "2-3",
    "scenes": [
        {"index": 0, "t": 0.0},
        {"index": 1, "t": 5.0},
        {"index": 1, "t": 10.0},
        {"index": 2, "t": 15.0},
    ],
    "so_canh": 3,
    "asl_giay": 20.333,
    "do_dai_giay": 61.0,
    "v3": {"a5": 2, "a6": 1, "c2": 2, "scenes": V3_SCENES, "confidence": 0.8},
}
# Bản phân tích cũ hơn (khác số cảnh) để kiểm "video_analyses mới nhất" – dữ liệu giả (D-025)
ANALYSIS_OLD: dict[str, Any] = {
    "pass": "2-3",
    "scenes": [{"index": i, "t": float(i)} for i in range(9)],
    "so_canh": 9,
    "asl_giay": 6.778,
    "do_dai_giay": 61.0,
    "v3": {
        "a5": 0,
        "a6": 0,
        "c2": 0,
        "scenes": [{"index": 0, "mo_ta": "Bản phân tích cũ", "loai_canh": None, "san_pham_xuat_hien": None}],
        "confidence": 0.3,
    },
}


# ---------------------------------------------------------------- phản hồi L2 – dữ liệu giả (D-025)
def _storyboard_media() -> list[dict[str, Any]]:
    return [
        {
            "tu_giay": 0.0,
            "den_giay": 3.2,
            "loai_canh": "can",
            "hanh_dong": "Người dùng cầm máy than nóng khi chơi game",
            "san_pham_hien": False,
            "chu_tren_man_hinh": "Nêu vấn đề máy nóng",
            "kieu_chu": "tieu_de",
            "chuyen_canh": "cat",
            "nhip_nhac": "nhanh",
        },
        {
            "tu_giay": 3.2,
            "den_giay": 9.0,
            "loai_canh": "can",
            # chép 9 âm tiết của SEGMENTS[1]; thay "sò lạnh" bằng ký hiệu còn 8 → EVAL-09 phải xóa (D-036)
            "hanh_dong": "gắn con sò lạnh này vào là mát lạnh",
            "san_pham_hien": True,
            "chu_tren_man_hinh": None,
            "kieu_chu": "khong",
            "chuyen_canh": "zoom",
            "nhip_nhac": "nhanh",
        },
        {
            "tu_giay": 9.0,
            "den_giay": 15.0,
            "loai_canh": "man_hinh",
            "hanh_dong": "Chỉ tay xuống giỏ hàng",
            "san_pham_hien": True,
            "chu_tren_man_hinh": "Kêu gọi mua",
            "kieu_chu": "nhan_manh",
            "chuyen_canh": "khong",
            "nhip_nhac": "vua",
        },
    ]


# Đoạn chép trong hook_dien_giai: "trời nóng chơi game điện thoại nóng ran cả tay" = 10 âm tiết của SEGMENTS[0];
# sau khi thay "chơi game" bằng ký hiệu còn 9 ≥ 8 (D-036)
HOOK_COPIED = "Mở đầu: trời nóng chơi game điện thoại nóng ran cả tay"
# Diễn giải ngắn trùng < 8 âm tiết: dài nhất "điện thoại nóng ran" = 4 từ liên tiếp → giữ nguyên
Y_CHINH_SHORT_OVERLAP = "Than điện thoại nóng ran khi chơi game"

L2_MEDIA_FEATURES: dict[str, Any] = {
    # các trường tất định model trả sai để kiểm việc ghi đè (so_canh/asl_giay/do_dai_giay lấy từ phân tích)
    "video_id": "",
    "schema_version": SCHEMA_VERSION,
    "sample_role": "control",
    "hook_type": "neu_van_de",
    "hook_dien_giai": HOOK_COPIED,
    "lo_san_pham_giay": 3.2,
    "format": "demo_dung_thu",
    "kieu_loi": "voiceover",
    "do_dai_giay": 99,
    "so_canh": 7,
    "asl_giay": 1.0,
    "cta_type": "truc_tiep",
    "cta_giay": 9.0,
    "nhac_gia": False,
    "nhac_khuyen_mai": False,
    "chu_tren_man_hinh": True,
    "claims": [{"tom_luoc": "Làm mát máy nhanh", "claim_type": "cong_dung", "giay": 4.0}],
    "video_ai": None,
    "storyboard": _storyboard_media(),
    "kich_ban_dien_giai": [
        {"phan": "hook", "tu_giay": 0.0, "den_giay": 3.2, "y_chinh": Y_CHINH_SHORT_OVERLAP},
        {"phan": "body", "tu_giay": 3.2, "den_giay": 9.0, "y_chinh": "Lắp thiết bị và máy mát nhanh"},
        {"phan": "cta", "tu_giay": 9.0, "den_giay": 15.0, "y_chinh": "Mời bấm giỏ để mua"},
    ],
    "nhac_mood": "sôi động",
    "storyboard_source": "operator",
    "transcript_has_timestamps": False,
    "keyframe_count": 0,
    "d1_raw_ref": "",
    "confidence": 0.8,
}

# Đường metadata_only: model tự tin quá mức (0,9) → phải cắt xuống ≤ 0,5 (mục 7.3 Lỗi & fallback)
L2_META_FEATURES: dict[str, Any] = {
    **{k: None for k in L2_MEDIA_FEATURES},
    "video_id": "",
    "schema_version": SCHEMA_VERSION,
    "sample_role": "product_lookup",
    "hook_type": "khac",
    "format": "demo_dung_thu",
    "claims": [],
    "storyboard": [],
    "kich_ban_dien_giai": [],
    "confidence": 0.9,
}

# Đường người vận hành: L2 điền mẫu từ phần mô tả; thiếu căn cứ → null (nhac_mood, cta_giay…)
L2_OPERATOR_FEATURES: dict[str, Any] = {
    **{k: None for k in L2_MEDIA_FEATURES},
    "video_id": "",
    "schema_version": SCHEMA_VERSION,
    "sample_role": "product_lookup",
    "hook_type": "neu_van_de",
    "hook_dien_giai": "Mở bằng nỗi khổ máy nóng khi chơi game",
    "format": "demo_dung_thu",
    "kieu_loi": "voiceover",
    "cta_type": "truc_tiep",
    "claims": [],
    "storyboard": [
        {
            "tu_giay": 0.0,
            "den_giay": 3.0,
            "loai_canh": "can",
            "hanh_dong": "Tay cầm máy đang chơi game, nhăn mặt vì nóng",
            "san_pham_hien": False,
            "chu_tren_man_hinh": None,
            "kieu_chu": None,
            "chuyen_canh": "cat",
            "nhip_nhac": None,
        },
        {
            "tu_giay": 3.0,
            "den_giay": 10.0,
            "loai_canh": "can",
            "hanh_dong": "Kẹp quạt tản nhiệt vào lưng máy, đèn bật",
            "san_pham_hien": True,
            "chu_tren_man_hinh": None,
            "kieu_chu": None,
            "chuyen_canh": None,
            "nhip_nhac": None,
        },
    ],
    "kich_ban_dien_giai": [
        {"phan": "hook", "tu_giay": 0.0, "den_giay": 3.0, "y_chinh": "Than máy nóng"},
        {"phan": "body", "tu_giay": 3.0, "den_giay": 10.0, "y_chinh": "Lắp quạt và thấy mát"},
    ],
    "nhac_mood": None,
    "storyboard_source": "operator",
    "confidence": 0.6,
}

# Ghi chú người vận hành – dữ liệu giả (D-025)
OPERATOR_NOTES = (
    "0-3 giây: cận tay cầm máy chơi game, nhăn mặt vì nóng. "
    "3-10 giây: kẹp quạt tản nhiệt vào lưng máy, đèn bật, sản phẩm lộ ở giây 3. "
    "Cuối: chỉ xuống giỏ hàng."
)


def l2_response(features: dict[str, Any]) -> dict[str, Any]:
    """Phản hồi L2 = L2Output {features, eval}; J8b (eval) ngoài phạm vi T4 → null."""
    return {"features": copy.deepcopy(features), "eval": None}


# ---------------------------------------------------------------- DB


def pilot_record(video_id: str) -> dict[str, Any]:
    """Record discovered_videos dựng từ CSV thật (load_pilot_videos)."""
    for record, _snap in load_pilot_videos(PILOT_CSV, PILOT_PRODUCT, "2026-12-10T00:00:00+00:00"):
        if record["video_id"] == video_id:
            return record
    raise KeyError(video_id)


def seed_video(
    conn: sqlite3.Connection,
    video_id: str = VID,
    *,
    download_status: str = "deleted",
    segments: list[dict[str, Any]] | None = None,
    phashes: list[dict[str, Any]] | None = None,
    analysis: dict[str, Any] | None = None,
) -> sqlite3.Row:
    """Nạp video thật rồi đặt trạng thái tải, lời thoại, pHash, phân tích (giả, D-025) như sau T2b."""
    upsert_video(conn, pilot_record(video_id))
    conn.execute(
        "UPDATE discovered_videos SET download_status = ?, transcript_text = ?, frame_phashes_json = ? "
        "WHERE video_id = ?",
        (
            download_status,
            None if segments is None else json.dumps(segments, ensure_ascii=False),
            None if phashes is None else json.dumps(phashes),
            video_id,
        ),
    )
    if analysis is not None:
        add_analysis(conn, video_id, analysis, created_at="2026-12-10 05:00:00")
    conn.commit()
    row = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    assert row is not None
    return row


def add_analysis(conn: sqlite3.Connection, video_id: str, analysis: dict[str, Any], *, created_at: str) -> None:
    conn.execute(
        "INSERT INTO video_analyses (analysis_id, video_id, analysis_json, model_ref, confidence, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            uuid.uuid4().hex,
            video_id,
            json.dumps(analysis, ensure_ascii=False),
            "fake/fake@none",
            analysis["v3"]["confidence"],
            created_at,
        ),
    )
    conn.commit()


def seed_media_video(conn: sqlite3.Connection, video_id: str = VID) -> sqlite3.Row:
    """Video đã tải và phân tích xong (D7 → Pass 2–3 → xóa file): có lời thoại mốc giây + cảnh V3."""
    return seed_video(conn, video_id, download_status="deleted", segments=SEGMENTS, phashes=PHASHES, analysis=ANALYSIS)


def features_rows(conn: sqlite3.Connection, video_id: str) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM video_features WHERE video_id = ?", (video_id,)).fetchall()

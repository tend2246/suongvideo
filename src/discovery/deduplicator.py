"""Khử trùng theo video_id và gộp bản ghi (mục 5.7 bước 1–2; DISC-03).

Gom cụm reup (J3) làm ở T3. Ở đây chỉ: cùng video_id → một dòng discovered_videos, gộp `source_paths`,
giữ `first_seen_at`, cập nhật `last_seen_at`, không ghi đè giá trị đã có bằng None.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from src.discovery.timeutil import epoch_to_iso, utc_now_iso

# trường record → cột discovered_videos (giá trị vô hướng)
_SCALAR = {
    "canonical_url": "canonical_url",
    "creator_id": "creator_id",
    "creator_name": "creator_name",
    "follower_count": "follower_count",
    "caption": "caption",
    "category_id": "category_id",
    "category_level": "category_level",
    "sound_id": "sound_id",
    "duration_sec": "duration_sec",
    "region": "region",
    "language": "language",
    "access_status": "access_status",
}
# trường danh sách → cột *_json, gộp không lặp
_LISTS = {
    "source_paths": "source_paths_json",
    "product_ids": "product_ids_json",
    "hashtags": "hashtags_json",
    "mentioned_products": "mentioned_products_json",
}


def _bool_int(v: Any) -> int | None:
    return None if v is None else int(bool(v))


def _merge_list(old_json: str | None, new: list[Any] | None) -> list[Any]:
    merged: list[Any] = list(json.loads(old_json)) if old_json else []
    for x in new or []:
        if x not in merged:
            merged.append(x)
    return merged


def _row_values(record: dict[str, Any]) -> dict[str, Any]:
    vals: dict[str, Any] = {col: record.get(key) for key, col in _SCALAR.items()}
    vals["posted_at"] = epoch_to_iso(record["posted_at"]) if isinstance(record.get("posted_at"), int) else None
    if isinstance(record.get("posted_at"), str):
        vals["posted_at"] = record["posted_at"]
    vals["source_updated_at"] = record.get("source_updated_at")  # epoch giây, như snapshot
    vals["is_ad"] = _bool_int(record.get("is_ad"))
    vals["is_brand_official"] = _bool_int(record.get("is_brand_official"))
    vals["media_rights_status"] = record.get("media_rights_status")
    vals["download_status"] = record.get("download_status")
    return vals


def upsert_video(conn: sqlite3.Connection, record: dict[str, Any]) -> bool:
    """Ghi video record; True nếu tạo dòng mới."""
    video_id = record.get("video_id")
    if not video_id:
        raise ValueError("record thiếu video_id")
    now = utc_now_iso()
    vals = _row_values(record)
    row = conn.execute("SELECT * FROM discovered_videos WHERE video_id = ?", (video_id,)).fetchone()
    if row is None:
        if not vals.get("canonical_url"):
            raise ValueError(f"video {video_id}: thiếu canonical_url")
        cols: dict[str, Any] = {k: v for k, v in vals.items() if v is not None}
        cols["video_id"] = video_id
        cols["provider_name"] = record.get("provider_name")
        for key, col in _LISTS.items():
            cols[col] = json.dumps(_merge_list(None, record.get(key)), ensure_ascii=False)
        # D-002, mục 5.8: video tham khảo luôn bắt đầu ở reference_only; đổi quyền chỉ qua rights guard
        cols["media_rights_status"] = "reference_only"
        cols["first_seen_at"] = now
        cols["last_seen_at"] = now
        names = ", ".join(cols)
        marks = ", ".join("?" for _ in cols)
        conn.execute(f"INSERT INTO discovered_videos ({names}) VALUES ({marks})", list(cols.values()))
        conn.commit()
        return True

    updates: dict[str, Any] = {}
    for col, v in vals.items():
        if v is None:
            continue  # không ghi đè giá trị có sẵn bằng None
        if col == "is_brand_official":
            v = max(int(row[col] or 0), v)
        if col in ("media_rights_status", "download_status") and row[col] is not None:
            continue  # trạng thái quyền và tải do rights guard và reference_fetcher quản lý
        updates[col] = v
    if row["provider_name"] is None and record.get("provider_name"):
        updates["provider_name"] = record["provider_name"]
    for key, col in _LISTS.items():
        if record.get(key):
            updates[col] = json.dumps(_merge_list(row[col], record.get(key)), ensure_ascii=False)
    updates["last_seen_at"] = now
    sets = ", ".join(f"{c} = ?" for c in updates)
    conn.execute(f"UPDATE discovered_videos SET {sets} WHERE video_id = ?", [*updates.values(), video_id])
    conn.commit()
    return False


# ---------------------------------------------------------------- J3: gom cụm reup (mục 5.7; TREND-02)


def _phash_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        value = json.loads(value)
    out: list[str] = []
    for item in value:
        h = item.get("phash") if isinstance(item, dict) else item
        if h:
            out.append(str(h))
    return out


def _transcript_text(value: Any) -> str | None:
    if not value:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return str(value)
    if isinstance(value, list):
        text = " ".join(str(s.get("text", "")) for s in value if isinstance(s, dict)).strip()
        return text or None
    return str(value)


def _mean_phash_distance(a: list[str], b: list[str]) -> float | None:
    """Khoảng cách trung bình: mỗi khung của a so với khung gần nhất của b."""
    if not a or not b:
        return None
    total = 0
    for ha in a:
        total += min(bin(int(ha, 16) ^ int(hb, 16)).count("1") for hb in b)
    return total / len(a)


def _same_scope(a: dict[str, Any], b: dict[str, Any]) -> bool:
    pa, pb = {str(p) for p in a.get("product_ids") or []}, {str(p) for p in b.get("product_ids") or []}
    if pa & pb:
        return True
    ca, cb = a.get("category_id"), b.get("category_id")
    # category_id của record là danh mục cấp 3 của sản phẩm gắn trong video (mục 5.7); thiếu → không cùng phạm vi
    return ca is not None and ca == cb


def _conditions(
    a: dict[str, Any], b: dict[str, Any], cfg: dict[str, Any], similarity: Callable[[str, str], float] | None
) -> int:
    met = 0
    dist = _mean_phash_distance(_phash_list(a.get("frame_phashes")), _phash_list(b.get("frame_phashes")))
    if dist is not None and dist <= float(cfg["phash_mean_hamming_max"]):
        met += 1
    ta, tb = _transcript_text(a.get("transcript")), _transcript_text(b.get("transcript"))
    if similarity is not None and ta and tb and similarity(ta, tb) >= float(cfg["transcript_similarity_min"]):
        met += 1
    sa, sb = a.get("sound_id"), b.get("sound_id")
    da, db = a.get("duration_sec"), b.get("duration_sec")
    if (
        sa
        and sa == sb
        and da is not None
        and db is not None
        and abs(float(da) - float(db)) <= float(cfg["duration_diff_max_sec"])
    ):
        met += 1
    return met


def cluster_reup(
    records: list[dict[str, Any]],
    cfg_trend: dict[str, Any],
    similarity: Callable[[str, str], float] | None = None,
) -> dict[str, Any]:
    """Gom cụm: cùng sản phẩm (hoặc cùng danh mục cấp 3) và thỏa ≥ min_conditions điều kiện.

    Thiếu dữ liệu cho điều kiện nào thì điều kiện đó không tính (không đoán). Bản đăng sớm nhất là gốc;
    bản còn lại `REPOST`. Cụm ≥ saturation_min_copies bản trong saturation_window_days ngày → bao_hoa.
    """
    cfg = cfg_trend["j3_reup"]
    ids = [str(r["video_id"]) for r in records]
    parent = {v: v for v in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            a, b = records[i], records[j]
            if _same_scope(a, b) and _conditions(a, b, cfg, similarity) >= int(cfg["min_conditions"]):
                parent[find(ids[i])] = find(ids[j])

    groups: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        groups.setdefault(find(str(r["video_id"])), []).append(r)

    clusters: list[dict[str, Any]] = []
    by_video: dict[str, dict[str, Any]] = {}
    window = float(cfg["saturation_window_days"]) * 86400
    for members in groups.values():
        members.sort(key=lambda r: (r.get("posted_at") is None, r.get("posted_at") or 0, str(r["video_id"])))
        original = str(members[0]["video_id"])
        cluster_id = f"C_{original}"
        times = sorted(int(m["posted_at"]) for m in members if m.get("posted_at") is not None)
        bao_hoa = any(
            sum(1 for t in times if start <= t <= start + window) >= int(cfg["saturation_min_copies"])
            for start in times
        )
        clusters.append(
            {
                "cluster_id": cluster_id,
                "video_ids": [str(m["video_id"]) for m in members],
                "original_id": original,
                "bao_hoa": bao_hoa,
            }
        )
        for m in members:
            vid = str(m["video_id"])
            by_video[vid] = {
                "cluster_id": cluster_id,
                "is_original": vid == original,
                "trend_label": None if vid == original else "REPOST",
                "bao_hoa": bao_hoa,
            }
    return {"clusters": clusters, "by_video": by_video}

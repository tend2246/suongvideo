"""Chuẩn hóa phản hồi FastMoss (nguồn D1) ra video record và metric snapshot (mục 5.5, 5.6).

Quy tắc chính:
- ID luôn là chuỗi; số dạng chuỗi được ép kiểu; mốc thời gian > 10^12 là mili giây.
- Giá chuẩn hóa ra đồng theo `price_display`. Giá số ở rank/video_search/video_detail là nguồn đọc
  sai dấu chấm phân cách nghìn rồi làm tròn 2 số lẻ: dùng được dưới 1 triệu, hỏng từ 1 triệu trở lên
  (fixture 10/12/2026: "1.143.072 ₫" → 1.14). Vì vậy không lấy giá số làm giá chuẩn.
- Trường nguồn không có → None, không điền 0, không nội suy. `orders` luôn None (Q-001).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

PROVIDER = "fastmoss_mcp"
COMPLETENESS_FIELDS = ["gmv", "units_sold", "views", "likes", "comments", "shares", "saves", "followers"]
_MS_THRESHOLD = 10**12
_HASHTAG = re.compile(r"#([^\s#]+)", re.UNICODE)
_DECIMAL_PRICE = re.compile(r"^\d+\.\d{1,2}$")

Pair = tuple[dict[str, Any], dict[str, Any]]


# ---------------------------------------------------------------- ép kiểu


def to_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def to_int(v: Any) -> int | None:
    f = to_float(v)
    return None if f is None else round(f)


def to_epoch_seconds(v: Any) -> int | None:
    n = to_int(v)
    if n is None:
        return None
    return n // 1000 if n > _MS_THRESHOLD else n


def _str_id(v: Any) -> str | None:
    if v is None or v == "":
        return None
    return str(v)


def _get(obj: Any, *path: str) -> Any:
    cur = obj
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _fold(s: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt (đ → d)."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _nfc_lower(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()


# ---------------------------------------------------------------- giá


def _parse_one_price(part: str) -> int | None:
    cleaned = re.sub(r"[^\d.,]", "", part)
    if not cleaned:
        return None
    if _DECIMAL_PRICE.match(cleaned):  # "1143072.00" – dấu chấm thập phân
        return round(float(cleaned))
    digits = re.sub(r"[.,]", "", cleaned)  # "1.143.072" – dấu chấm phân cách nghìn
    return int(digits) if digits else None


def parse_price_display(s: str | None) -> tuple[int | None, int | None]:
    """Chuỗi giá hiển thị → (min, max) theo đồng."""
    if not s:
        return None, None
    parts = [p for p in re.split(r"\s-\s|\s+-\s+", s) if p.strip()]
    values = [v for v in (_parse_one_price(p) for p in parts) if v is not None]
    if not values:
        return None, None
    return min(values), max(values)


def numeric_price_to_vnd(value: Any, tool: str, cfg: dict[str, Any]) -> float | None:
    """Giá số của tool → đồng theo `price_unit` (dong ×1, nghin_dong ×1000)."""
    f = to_float(value)
    if f is None:
        return None
    unit = (cfg.get("price_unit") or {}).get(tool)
    if unit == "dong":
        return f
    if unit == "nghin_dong":
        return f * 1000
    raise ValueError(f"không rõ đơn vị giá của tool {tool!r} trong price_unit")


# ---------------------------------------------------------------- hàng quà tặng (mục 5.9 J2B bước 3)


def _l3_name(product: dict[str, Any]) -> str | None:
    for path in (("category", "l3", "name"), ("category_l3", "name"), ("category_l3_name",)):
        v = _get(product, *path)
        if v:
            return str(v)
    return None


def _display_prices(product: dict[str, Any]) -> list[int]:
    out: list[int] = []
    for key in ("price_display", "floor_price_display", "ceiling_price_display"):
        lo, hi = parse_price_display(product.get(key))
        out += [v for v in (lo, hi) if v is not None]
    for key in ("price_min_vnd", "price_max_vnd"):
        v = to_int(product.get(key))
        if v is not None:
            out.append(v)
    return out


def is_gift_suspect(product: dict[str, Any], cfg: dict[str, Any]) -> bool:
    rules = cfg.get("gift_rules") or {}
    title = _nfc_lower(str(product.get("title") or ""))
    if any(_nfc_lower(kw) in title for kw in rules.get("title_keywords", [])):
        return True
    l3 = _l3_name(product)
    if l3 and _nfc_lower(l3) in {_nfc_lower(n) for n in rules.get("category_l3_names", [])}:
        return True
    commission = to_float(product.get("commission_rate_percent"))
    if commission is not None and commission == 0:
        suffixes = [str(s) for s in rules.get("zero_commission_price_suffixes", [])]
        for price in _display_prices(product):
            if any(str(price).endswith(sfx) for sfx in suffixes):
                return True
    return False


# ---------------------------------------------------------------- tài khoản shop/thương hiệu


def is_brand_official(
    *,
    creator_uid: Any,
    creator_handle: str | None,
    shop_id: Any,
    shop_name: str | None,
    cfg: dict[str, Any],
) -> bool:
    rules = cfg.get("brand_official") or {}
    uid, sid = _str_id(creator_uid), _str_id(shop_id)
    if rules.get("match_shop_id", True) and uid and sid and uid == sid:
        return True
    if not rules.get("match_shop_name_tokens", True) or not shop_name or not creator_handle:
        return False
    min_len = int(rules.get("min_token_len", 4))
    stop = {_fold(str(w)) for w in rules.get("stopwords", [])}
    handle = _fold(creator_handle)
    tokens = {t for t in re.split(r"[^a-z0-9]+", _fold(shop_name)) if len(t) >= min_len and t not in stop}
    return any(t in handle for t in tokens)


# ---------------------------------------------------------------- sản phẩm


def normalize_rank_products(resp: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in resp.get("list") or []:
        lo, hi = parse_price_display(raw.get("price_display"))
        out.append(
            {
                "product_id": _str_id(raw.get("product_id")),
                "title": raw.get("title"),
                "category_l1_id": _str_id(_get(raw, "category", "l1", "id")),
                "category_l2_id": _str_id(_get(raw, "category", "l2", "id")),
                "category_l3_id": _str_id(_get(raw, "category", "l3", "id")),
                "category_l3_name": _get(raw, "category", "l3", "name"),
                "shop_id": _str_id(_get(raw, "shop", "shop_id")),
                "shop_name": _get(raw, "shop", "shop_name"),
                "price_min_vnd": lo,
                "price_max_vnd": hi,
                "commission_rate_percent": to_float(raw.get("commission_rate_percent")),
                "period_gmv": to_int(raw.get("period_gmv")),
                "period_units_sold": to_int(raw.get("period_units_sold")),
                "units_sold_growth_rate_percent": to_float(raw.get("units_sold_growth_rate_percent")),
                "region": raw.get("region"),
                "orders": None,  # Q-001
                "nghi_qua_tang": is_gift_suspect(raw, cfg),
            }
        )
    return out


def normalize_product_detail(
    resp: dict[str, Any], cfg: dict[str, Any], product_id: str | None = None
) -> dict[str, Any]:
    """product_detail_info: giá theo đồng. Phản hồi không có trường product_id → lấy từ tham số hoặc detail_url."""
    p = resp.get("product") or {}
    pid = _str_id(p.get("product_id")) or product_id
    if pid is None:
        m = re.search(r"/product/(\d+)", str(p.get("detail_url") or ""))
        pid = m.group(1) if m else None
    lo, _ = parse_price_display(p.get("floor_price_display"))
    _, hi = parse_price_display(p.get("ceiling_price_display"))
    tool = str(cfg["tools"]["product_detail"]["tool"])
    if lo is None:
        f = numeric_price_to_vnd(p.get("floor_price"), tool, cfg)
        lo = None if f is None else round(f)
    if hi is None:
        f = numeric_price_to_vnd(p.get("ceiling_price"), tool, cfg)
        hi = None if f is None else round(f)
    return {
        "product_id": pid,
        "title": p.get("title"),
        "price_min_vnd": lo,
        "price_max_vnd": hi,
        "category_l1_id": _str_id(_get(p, "category_l1", "id")),
        "category_l2_id": _str_id(_get(p, "category_l2", "id")),
        "category_l3_id": _str_id(_get(p, "category_l3", "id")),
        "category_l3_name": _get(p, "category_l3", "name"),
        "shop_id": _str_id(_get(resp, "shop", "shop_id")),
        "shop_name": _get(resp, "shop", "shop_name"),
        "commission_rate_percent": to_float(p.get("commission_rate_percent")),
        "total_units_sold": to_int(p.get("total_units_sold")),
        "total_gmv": to_int(p.get("total_gmv")),
        "linked_video_count": to_int(p.get("linked_video_count")),
        "region": p.get("region"),
        "orders": None,  # Q-001
        "nghi_qua_tang": is_gift_suspect(p, cfg),
    }


# ---------------------------------------------------------------- video


def _canonical(handle: str | None, video_id: str | None, fallback: str | None) -> str | None:
    if handle and video_id:
        return f"https://www.tiktok.com/@{handle}/video/{video_id}"
    return fallback or None


def _hashtags(caption: str | None) -> list[str]:
    if not caption:
        return []
    seen: list[str] = []
    for tag in _HASHTAG.findall(caption):
        if tag not in seen:
            seen.append(tag)
    return seen


def _ad_gmv(is_ad: bool | None, gmv: float | int | None) -> float | int | None:
    if is_ad is None:
        return None
    if is_ad:
        return gmv
    return 0


def _bool_or_none(v: Any) -> bool | None:
    return None if v is None else bool(v)


def _record(
    *,
    video_id: str | None,
    handle: str | None,
    url_fallback: str | None,
    creator_id: str | None,
    creator_name: str | None,
    follower_count: int | None,
    caption: str | None,
    product_ids: list[str],
    duration: Any,
    posted_at: Any,
    region: str | None,
    is_ad: bool | None,
    is_brand: bool | None,
    source_updated_at: int | None,
    source_path: str | None,
    linked_prices: list[dict[str, int | None]],
) -> dict[str, Any]:
    return {
        "video_id": video_id,
        "canonical_url": _canonical(handle, video_id, url_fallback),
        "provider_name": PROVIDER,
        "creator_id": creator_id,
        "creator_name": creator_name,
        "follower_count": follower_count,
        "caption": caption,
        "hashtags": _hashtags(caption),
        "product_ids": product_ids,
        "duration_sec": to_float(duration),
        "posted_at": to_epoch_seconds(posted_at),
        "region": region,
        "is_ad": is_ad,
        "is_brand_official": is_brand,
        "source_updated_at": source_updated_at,
        "source_paths": [source_path] if source_path else [],
        "media_rights_status": "reference_only",
        "download_status": "none",
        "linked_prices": linked_prices,
    }


def _snapshot(
    *,
    video_id: str | None,
    observed_at: str,
    window_days: int | None,
    gmv: Any,
    units: Any,
    eng: dict[str, Any],
    followers: int | None,
    is_ad: bool | None,
    call_type: str,
    raw_ref: str | None,
    source_updated_at: int | None,
) -> dict[str, Any]:
    gmv_v = to_int(gmv)
    return {
        "video_id": video_id,
        "observed_at": observed_at,
        "window_days": window_days,
        "gmv": gmv_v,
        "orders": None,  # Q-001: FastMoss chỉ có số món bán
        "units_sold": to_int(units),
        "views": to_int(eng.get("play_count")),
        "likes": to_int(eng.get("like_count")),
        "comments": to_int(eng.get("comment_count")),
        "shares": to_int(eng.get("share_count")),
        "saves": to_int(eng.get("favorite_count")),
        "followers": followers,
        "ad_flag": is_ad,
        "ad_gmv": _ad_gmv(is_ad, gmv_v),
        "provider": PROVIDER,
        "call_type": call_type,
        "raw_ref": raw_ref,
        "source_updated_at": source_updated_at,
    }


def _linked_price(product: dict[str, Any]) -> dict[str, int | None] | None:
    lo, hi = parse_price_display(product.get("price_display"))
    if lo is None:
        return None
    return {"price_min_vnd": lo, "price_max_vnd": hi}


def normalize_product_video_list(
    resp: dict[str, Any],
    cfg: dict[str, Any],
    observed_at: str,
    raw_ref: str | None = None,
    shop_name: str | None = None,
) -> list[Pair]:
    """product_video_list (J2A): source_path product, call_type list. Nguồn không có saves, followers, giá."""
    product_id = _str_id(resp.get("product_id"))
    resp_window = to_int(resp.get("time_range_days"))
    out: list[Pair] = []
    for v in resp.get("videos") or []:
        vid = _str_id(v.get("video_id"))
        meta = v.get("video_meta") or {}
        creator = v.get("creator") or {}
        contrib = v.get("product_contribution") or {}
        is_ad = _bool_or_none(_get(v, "traffic_flags", "is_ad"))
        handle = creator.get("creator_handle")
        window = to_int(contrib.get("metric_window_days"))
        rec = _record(
            video_id=vid,
            handle=handle,
            url_fallback=meta.get("tiktok_url"),
            creator_id=_str_id(creator.get("creator_uid")),
            creator_name=creator.get("nickname") or handle,
            follower_count=to_int(creator.get("follower_count")),
            caption=meta.get("caption_text"),
            product_ids=[product_id] if product_id else [],
            duration=meta.get("duration_seconds"),
            posted_at=meta.get("published_at"),
            region=meta.get("region"),
            is_ad=is_ad,
            is_brand=is_brand_official(
                creator_uid=creator.get("creator_uid"),
                creator_handle=handle,
                shop_id=contrib.get("shop_id"),
                shop_name=shop_name,
                cfg=cfg,
            ),
            source_updated_at=to_epoch_seconds(meta.get("updated_at_ts")),
            source_path="product",
            linked_prices=[],
        )
        snap = _snapshot(
            video_id=vid,
            observed_at=observed_at,
            window_days=window if window is not None else resp_window,
            gmv=contrib.get("window_gmv"),
            units=contrib.get("window_units_sold"),
            eng=v.get("engagement_metrics") or {},
            followers=to_int(creator.get("follower_count")),
            is_ad=is_ad,
            call_type="list",
            raw_ref=raw_ref,
            source_updated_at=rec["source_updated_at"],
        )
        out.append((rec, snap))
    return out


def _search_items(resp: dict[str, Any]) -> list[dict[str, Any]]:
    videos = resp.get("videos")
    if isinstance(videos, dict):
        return list(videos.get("items") or [])
    if isinstance(videos, list):
        return videos
    return []


def normalize_video_search(
    resp: dict[str, Any],
    cfg: dict[str, Any],
    observed_at: str,
    raw_ref: str | None = None,
    category_id: str | None = None,
    window_days: int | None = None,
) -> list[Pair]:
    """video_search (J2B, G28): source_path category, call_type rank.

    Bộ lọc danh mục của nguồn khớp khi video gắn ít nhất 1 sản phẩm thuộc danh mục, nên khi có
    `category_id` chỉ giữ video có sản phẩm thuộc danh mục trong `linked_products`.
    """
    out: list[Pair] = []
    for item in _search_items(resp):
        linked = item.get("linked_products") or []
        products = [lp.get("product") or {} for lp in linked]
        if category_id is not None:
            cats = {_str_id(_get(p, "category", "category_id")) for p in products}
            if str(category_id) not in cats:
                continue
        vid = _str_id(item.get("video_id"))
        creator = item.get("creator") or {}
        handle = creator.get("creator_handle")
        is_ad = _bool_or_none(_get(item, "traffic_flags", "is_ad"))
        followers = to_int(creator.get("follower_count"))
        prices = [lp for lp in (_linked_price(p) for p in products) if lp is not None]
        rec = _record(
            video_id=vid,
            handle=handle,
            url_fallback=item.get("video_url"),
            creator_id=_str_id(creator.get("creator_uid")),
            creator_name=creator.get("nickname") or handle,
            follower_count=followers,
            caption=item.get("caption_text"),
            product_ids=[pid for pid in (_str_id(p.get("product_id")) for p in products) if pid],
            duration=item.get("duration_seconds"),
            posted_at=item.get("published_at_ts"),
            region=item.get("region") or creator.get("region"),
            is_ad=is_ad,
            is_brand=None,  # video_search không có shop_id của sản phẩm: chưa xác định, không ghi False
            source_updated_at=to_epoch_seconds(item.get("updated_at_ts")),
            source_path="category",
            linked_prices=prices,
        )
        snap = _snapshot(
            video_id=vid,
            observed_at=observed_at,
            window_days=window_days,
            gmv=_get(item, "commerce_metrics", "video_attributed_gmv"),
            units=_get(item, "commerce_metrics", "video_attributed_units_sold"),
            eng=item.get("engagement_metrics") or {},
            followers=followers,
            is_ad=is_ad,
            call_type="rank",
            raw_ref=raw_ref,
            source_updated_at=rec["source_updated_at"],
        )
        out.append((rec, snap))
    return out


def normalize_video_detail(
    resp: dict[str, Any],
    cfg: dict[str, Any],
    observed_at: str,
    raw_ref: str | None = None,
    shop_name: str | None = None,
) -> Pair:
    """video_detail_analysis (J5, J2E): source_path detail, call_type detail; có updated_at_ts (G5)."""
    video = resp.get("video") or {}
    creator = resp.get("creator") or {}
    items = _get(resp, "linked_products", "items") or []
    products = [it.get("product") or {} for it in items]
    vid = _str_id(video.get("video_id"))
    handle = creator.get("creator_handle")
    is_ad = _bool_or_none(_get(video, "traffic_flags", "is_ad"))
    followers = to_int(creator.get("follower_count"))
    seller_ids = [_str_id(p.get("seller_id")) for p in products]
    creator_uid = creator.get("creator_uid") or video.get("creator_uid")
    is_brand = any(
        is_brand_official(creator_uid=creator_uid, creator_handle=handle, shop_id=sid, shop_name=shop_name, cfg=cfg)
        for sid in (seller_ids or [None])
    )
    rec = _record(
        video_id=vid,
        handle=handle,
        url_fallback=video.get("video_url"),
        creator_id=_str_id(creator_uid),
        creator_name=creator.get("nickname") or handle,
        follower_count=followers,
        caption=video.get("caption_text"),
        product_ids=[pid for pid in (_str_id(p.get("product_id")) for p in products) if pid],
        duration=video.get("duration_seconds"),
        posted_at=video.get("published_at_ts"),
        region=video.get("region"),
        is_ad=is_ad,
        is_brand=is_brand,
        source_updated_at=to_epoch_seconds(video.get("updated_at_ts")),
        source_path=None,  # chi tiết (J5, J2E) không thêm đường nguồn; J2E do nơi gọi gán "manual" (mục 5.5)
        linked_prices=[lp for lp in (_linked_price(p) for p in products) if lp is not None],
    )
    snap = _snapshot(
        video_id=vid,
        observed_at=observed_at,
        window_days=None,
        gmv=_get(resp, "linked_products", "summary", "video_attributed_gmv"),
        units=_get(resp, "linked_products", "summary", "video_attributed_units_sold"),
        eng=video.get("engagement_metrics") or {},
        followers=followers,
        is_ad=is_ad,
        call_type="detail",
        raw_ref=raw_ref,
        source_updated_at=rec["source_updated_at"],
    )
    return rec, snap


def is_empty_response(resp: Any) -> bool:
    """Phản hồi không có bản ghi nào (để áp zero_result_free)."""
    if resp is None or resp == [] or resp == {}:
        return True
    if isinstance(resp, dict):
        for key in ("videos", "list", "items"):
            if key in resp:
                val = resp[key]
                if isinstance(val, dict):
                    val = val.get("items")
                return not val
        if "product" in resp:
            return not resp["product"]
        if "video" in resp:
            return not resp["video"]
    return False


def completeness(snapshot: dict[str, Any], fields: list[str] | None = None) -> float:
    """Tỷ lệ trường chỉ số có dữ liệu (0 vẫn tính là có)."""
    fs = fields if fields is not None else COMPLETENESS_FIELDS
    if not fs:
        return 0.0
    return sum(1 for f in fs if snapshot.get(f) is not None) / len(fs)

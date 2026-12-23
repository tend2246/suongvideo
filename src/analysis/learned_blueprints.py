"""Blueprint cho Plan A từ bộ video học của giai đoạn tìm gen (mục 7.3, 7.4, 8.2, 8.5; D-063, D-084).

Bộ học đã có lời thoại có mốc giây và cảnh V3 nên không phải tải lại gì: chọn video bán tốt → L2 dựng storyboard →
L2 chấm từng tiêu chí (J8b) → video `MAU_HOC` thành blueprint (`blueprint_builder`). Làm trong DB riêng; DB của giai
đoạn trước chỉ được đọc. Lời thoại gốc chỉ vào prompt L2 và bước chặn chép (REF-06).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, create_model

from src.analysis.blueprint_builder import BlueprintError, Embedder, build_blueprint
from src.analysis.blueprint_schema import Blueprint
from src.analysis.blueprint_steps import load_steps, step_menu
from src.assets.own_label import LabelError, ask_json
from src.core.db import open_db
from src.core.schemas import EvalProfile
from src.evaluation.anti_copy import rewrite_copied
from src.evaluation.eval_config import load_eval_config
from src.evaluation.feature_extractor import extract_features, storyboard_inputs
from src.evaluation.profile import load_core, load_preset
from src.models.config import REPO_ROOT
from src.models.gateway import ModelGateway, SourceTextLeak
from src.pilot.grading import GradeOutcome, grade_videos, pilot_profile

PROMPTS = REPO_ROOT / "prompts" / "L2"
MATCH_ORDER = ("direct_match", "equivalent_match", "category_match")  # mục 8.5
NOT_ASKED = {"A-7", "A-8"}  # code tự để trống: chưa có vật mang trend và phân vị ASL (S-017, 7.4)


@dataclass(frozen=True)
class Source:
    """Một video học đủ điều kiện làm nguồn."""

    video_id: str
    relevance: str
    gmv: float
    units: int
    product_title: str
    paid: bool


class ScoredCriterion(BaseModel):
    id: str
    thay_gi: str
    giay: float | None
    muc: Literal[0, 1, 2] | None


class ScrapedScore(BaseModel):
    tieu_chi: list[ScoredCriterion]


class RewordedLine(BaseModel):
    so: int
    y: str


class Reworded(BaseModel):
    cau: list[RewordedLine]


# ---------------------------------------------------------------- chọn nguồn


def pick_sources(rows: Iterable[Mapping[str, str]], words: Mapping[str, int], cfg: Mapping[str, Any]) -> list[Source]:
    """Video bán tốt, cùng loại hàng, đủ lời và đủ dài; xếp theo mức khớp rồi GMV (mục 8.5, 23.1)."""
    least = float(load_eval_config()["blueprint"]["min_source_duration_sec"])
    found: list[tuple[Source, str]] = []
    for r in rows:
        tier = cfg["tiers"].get(r["nhom"])
        units = int(r["units_sold"] or 0)
        seconds = float(r["duration_s"] or 0)
        if tier is None or r["nhom_ban"] != "tot" or units < cfg["min_units"]:
            continue
        if not least <= seconds <= cfg["max_duration_sec"] or words.get(r["video_id"], 0) < cfg["min_words"]:
            continue
        gmv = units * float(r["gia_dong"] or 0)
        paid = r["is_ad"] == "1"
        found.append((Source(r["video_id"], tier, gmv, units, r["product_title"], paid), r["product_id"]))
    found.sort(key=lambda f: (MATCH_ORDER.index(f[0].relevance), -f[0].gmv, f[0].video_id))
    per_product: Counter[str] = Counter()
    out: list[Source] = []
    for source, product_id in found:
        if per_product[product_id] < cfg["max_per_product"]:
            per_product[product_id] += 1
            out.append(source)
    return out[: cfg["top"]]


def spoken_words(conn: sqlite3.Connection) -> dict[str, int]:
    """Số từ trong lời thoại của từng video."""
    out: dict[str, int] = {}
    for r in conn.execute("SELECT video_id, transcript_text FROM discovered_videos WHERE transcript_text IS NOT NULL"):
        segments = json.loads(r["transcript_text"])
        out[r["video_id"]] = sum(len(str(s.get("text", "")).split()) for s in segments if isinstance(s, dict))
    return out


def import_learning(conn: sqlite3.Connection, learning_db: Path, picks: Sequence[Source]) -> None:
    """Chép video và phân tích cảnh từ DB học; DB học không bị ghi. `video_features` không chép vì bản cũ rỗng."""
    with tempfile.TemporaryDirectory() as tmp:
        old = open_db(Path(shutil.copy2(learning_db, Path(tmp) / "hoc.db")))
        try:
            for table in ("discovered_videos", "video_analyses"):
                rows = old.execute(f"SELECT * FROM {table}").fetchall()
                if rows:
                    names = rows[0].keys()
                    marks = ", ".join("?" * len(names))
                    conn.executemany(
                        f"INSERT OR IGNORE INTO {table} ({', '.join(names)}) VALUES ({marks})",
                        [tuple(r) for r in rows],
                    )
        finally:
            old.close()
    conn.executemany(
        "UPDATE discovered_videos SET relevance_class = ?, trend_label = COALESCE(?, trend_label) WHERE video_id = ?",
        [(s.relevance, "PAID_DRIVEN" if s.paid else None, s.video_id) for s in picks],
    )
    conn.commit()


# ---------------------------------------------------------------- phân tích và chấm


def learned_profile() -> EvalProfile:
    return pilot_profile(load_eval_config()["blueprint"]["learned"]["preset"])


def criteria_to_ask(profile: EvalProfile) -> list[dict[str, Any]]:
    known = [*load_core()["criteria"], *(load_preset(profile.preset).get("extra_criteria") or [])]
    wanted = {c.id for c in profile.criteria} - NOT_ASKED
    return [{"id": c["id"], "name": c["name"], "anchors": c["anchors"]} for c in known if c["id"] in wanted]


def _reworder(gateway: ModelGateway, max_words: int) -> Callable[[list[str]], list[str]]:
    def run(texts: list[str]) -> list[str]:
        try:
            got = ask_json(
                gateway, "L2", Reworded, PROMPTS / "reword_v1.md", {"cau": texts, "max_verbatim_words": max_words}
            )
        except LabelError:
            return []
        by_no = {c.so: c.y for c in got.cau}
        return [by_no.get(i, "") for i in range(1, len(texts) + 1)]

    return run


def _eval_block(
    gateway: ModelGateway, inputs: dict[str, Any], features: dict[str, Any], profile: EvalProfile, product: str
) -> dict[str, Any] | None:
    """Khối `eval` của L2. Tách khỏi lần gọi dựng storyboard: một schema gộp cả hai quá dài cho model đang dùng."""
    asked = criteria_to_ask(profile)
    story = {
        k: features.get(k) for k in ("hook_type", "lo_san_pham_giay", "cta_type", "storyboard", "kich_ban_dien_giai")
    }
    variables = {
        "tieu_chi": asked, "product": product, "do_dai": inputs["do_dai_giay"],
        "storyboard": json.dumps(story, ensure_ascii=False),
        "transcript": json.dumps(inputs["transcript_segments"], ensure_ascii=False),
    }  # fmt: skip
    try:
        got = ask_json(gateway, "L2", ScrapedScore, PROMPTS / "score_v1.md", variables, subject_ref=inputs["video_id"])
    except LabelError:
        return None
    ids = {c["id"] for c in asked}
    scores: dict[str, Any] = {}
    for t in got.tieu_chi:
        if t.id in ids:
            when = "" if t.giay is None else f"{t.giay:g} giây: "
            scores[t.id] = {"score": t.muc, "evidence": when + t.thay_gi, "by": "llm"}
    return {"scores": scores}


def study(
    conn: sqlite3.Connection, gateway: ModelGateway, source: Source, *, product: str, cfg: dict[str, Any]
) -> GradeOutcome:
    """Storyboard (J8a) rồi điểm và nhãn (J8b) của một video. Đã chấm thì trả lại kết quả cũ."""
    vid, profile = source.video_id, learned_profile()
    seen = grade_videos(conn, video_ids=[vid], eval_blocks={}, profile=profile)[0]
    if seen.status == "already_graded":
        return seen
    inputs = storyboard_inputs(conn, vid)
    if not inputs["transcript_has_timestamps"] or not inputs["scenes"]:
        return GradeOutcome(vid, "no_features", reason="bộ học thiếu lời thoại hoặc cảnh của video này")
    found = extract_features(
        conn, gateway, vid, sample_role="top_trend", product_context={"ten": product}, cfg=cfg,
        storyboard_dir=REPO_ROOT / cfg["j8a"]["storyboard_dir"],
        rewriter=_reworder(gateway, int(cfg["anti_copy"]["max_verbatim_words"])),
    )  # fmt: skip
    if not found["features"]:
        return GradeOutcome(vid, "no_features", reason=found.get("error"))
    block = _eval_block(gateway, inputs, found["features"], profile, source.product_title)
    return grade_videos(conn, video_ids=[vid], eval_blocks={vid: block}, profile=profile)[0]


# ---------------------------------------------------------------- dàn ý của video nguồn


def outline(said: Mapping[int, str], segments: Sequence[Mapping[str, Any]], *, most: int) -> list[str]:
    """Bước của từng đoạn lời (đếm từ 1) → thứ tự bước. Các đoạn đầu cùng một mã là câu mở đầu nên không tính;
    bước lặp lại giữ lần nói đầu tiên; quá `most` bước thì bỏ bước nói ngắn nhất."""
    codes = [said.get(i, "") for i in range(1, len(segments) + 1)]
    opening = next((i for i, c in enumerate(codes) if c != codes[0]), len(codes)) if codes else 0
    seconds: dict[str, float] = {}
    for code, s in list(zip(codes, segments, strict=True))[opening:]:
        if code in load_steps()["steps"]:
            seconds[code] = seconds.get(code, 0) + float(s["end"]) - float(s["start"])
    longest = set(sorted(seconds, key=lambda c: -seconds[c])[:most])
    return [c for c in seconds if c in longest]


def _tag_schema() -> type[BaseModel]:
    """Mã bước là danh sách đóng ngay trong schema, model không viết được mã lạ."""
    code: Any = Literal[("mo_dau", *load_steps()["steps"], "keu_goi")]
    tag: Any = create_model("StepTag", so=(int, ...), buoc=(code, ...))
    tags: type[BaseModel] = create_model("StepTags", doan=(list[tag], ...))
    return tags


def source_steps(conn: sqlite3.Connection, gateway: ModelGateway, video_id: str, cfg: Mapping[str, Any]) -> list[str]:
    """`body.sequence` lấy từ lời có mốc giây của video nguồn. Để L5 tự chọn thì nó chép nguyên danh mục (D-084)."""
    segments = storyboard_inputs(conn, video_id)["transcript_segments"]
    shown = [
        {"so": i, "giay": round(float(s["end"]) - float(s["start"])), "text": s["text"]}
        for i, s in enumerate(segments, 1)
    ]
    variables = {"steps": step_menu(), "doan": shown}
    try:
        got = ask_json(gateway, "L2", _tag_schema(), PROMPTS / "steps_v1.md", variables, subject_ref=video_id)
    except LabelError:
        return []
    said = {t["so"]: t["buoc"] for t in got.model_dump()["doan"]}
    return outline(said, segments, most=int(cfg["blueprint"]["learned"]["max_steps"]))


# ---------------------------------------------------------------- blueprint


def _all(conn: sqlite3.Connection, product_id: str) -> list[tuple[Blueprint, str]]:
    rows = conn.execute(
        "SELECT b.blueprint_json, b.source_video_ids_json FROM creative_blueprints b WHERE b.product_id = ? "
        "AND b.blueprint_mode = 'one_to_one' ORDER BY b.version",
        (product_id,),
    ).fetchall()
    newest = {r["source_video_ids_json"]: Blueprint.model_validate_json(r["blueprint_json"]) for r in rows}
    tiers = {
        r["video_id"]: r["relevance_class"]
        for r in conn.execute("SELECT video_id, relevance_class FROM discovered_videos")
    }
    return [(bp, tiers.get(bp.source_video_ids[0]) or MATCH_ORDER[-1]) for bp in newest.values()]


def listing(conn: sqlite3.Connection, product_id: str) -> list[Blueprint]:
    """Blueprint chưa bị bỏ, theo mức khớp rồi CQI (mục 8.5)."""
    kept = [(bp, tier) for bp, tier in _all(conn, product_id) if bp.review_status != "rejected"]
    kept.sort(key=lambda k: (MATCH_ORDER.index(k[1]), -(k[0].source_eval[0].cqi or 0), k[0].blueprint_id))
    return [bp for bp, _ in kept]


def prepare(
    conn: sqlite3.Connection,
    gateway: ModelGateway,
    picks: Sequence[Source],
    product_id: str,
    *,
    want: int,
    product: str,
    cfg: dict[str, Any],
    embedder: Embedder | None = None,
    say: Callable[[str], None] = print,
) -> list[Blueprint]:
    """Lập thêm cho đủ `want` blueprint chưa bị bỏ. Trả về những bản vừa lập."""
    have = listing(conn, product_id)
    if len(have) >= want:
        return []
    used = {bp.source_video_ids[0] for bp, _ in _all(conn, product_id)}
    todo = [s for s in picks if s.video_id not in used]
    learned: list[tuple[Source, float, list[str]]] = []
    for source in todo:
        if len(learned) >= max(want, int(cfg["blueprint"]["learned"]["study"])) - len(have):
            break
        steps = source_steps(conn, gateway, source.video_id, cfg)  # vài giây; học kỹ mất vài phút nên làm sau
        if len(steps) < int(cfg["blueprint"]["learned"]["min_steps"]):
            say(f"  Video {source.video_id}: dàn ý quá ngắn ({', '.join(steps) or 'không rõ'}), không dùng")
            continue
        got = study(conn, gateway, source, product=product, cfg=cfg)
        if got.label == "MAU_HOC":
            learned.append((source, got.cqi or 0, steps))
            say(f"  Video {source.video_id}: học được, điểm nội dung {got.cqi or 0:.2f}/1")
        else:
            say(f"  Video {source.video_id}: bỏ qua ({': '.join(filter(None, (got.label or got.status, got.reason)))})")
    learned.sort(key=lambda s: (MATCH_ORDER.index(s[0].relevance), -s[1]))
    built: list[Blueprint] = []
    for source, _, steps in learned:
        if len(have) + len(built) >= want:
            break
        try:
            built.append(build_blueprint(conn, gateway, source.video_id, product_id, embedder=embedder, sequence=steps))
        except (BlueprintError, SourceTextLeak) as exc:
            say(f"  Video {source.video_id}: chưa lập được blueprint ({exc})")
    return built


def still_excluded(conn: sqlite3.Connection, bp: Blueprint) -> list[dict[str, Any]]:
    """`claims_excluded` tính lại theo thông tin đang được xác minh: người bán có thể khai thêm về sau."""
    verified = {
        r["claim_type"]
        for r in conn.execute(
            "SELECT claim_type FROM product_claims WHERE product_id = ? AND verification_status = 'verified'",
            (bp.product_id,),
        )
    }
    return [c for c in bp.claims_excluded if c.get("claim_type") not in verified]


__all__ = [
    "Blueprint",
    "Source",
    "criteria_to_ask",
    "import_learning",
    "learned_profile",
    "listing",
    "outline",
    "pick_sources",
    "prepare",
    "rewrite_copied",
    "source_steps",
    "spoken_words",
    "still_excluded",
    "study",
]

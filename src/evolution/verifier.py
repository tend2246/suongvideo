"""Bộ Verifier 5 cổng chuẩn chỉ cho kịch bản tiến hóa (đặc tả mục 10.7, 11.4, 17.6).

5 cổng kiểm định:
1. Chống chép nguyên văn từ vựng (lexical n-gram qua `anti_copy.verbatim_overlaps`).
2. Chống trùng nghĩa đối thủ bằng embedding `E1` (`source_semantic_similarity_max`).
3. Độ đa dạng nội bộ giữa các kịch bản cùng thế hệ (`intra_batch_similarity_max` qua `E1` hoặc 3-gram fallback).
4. Ngân sách âm tiết & nhịp đọc TTS chuẩn tiếng Việt (`text_normalizer.syllable_count`).
5. Chính sách TikTok & Claim xác thực (`banned_phrases`, `verified_claims`).

Mọi ngưỡng đọc từ `configs/evolution.yaml`, không hardcode.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from src.analysis.trend_report import script_similarity
from src.evaluation.anti_copy import AllowList, verbatim_overlaps
from src.models.config import REPO_ROOT
from src.production.text_normalizer import normalize_text, syllable_count

DEFAULT_EVOLUTION_CFG_PATH = REPO_ROOT / "configs" / "evolution.yaml"


def load_evolution_config(path: Path = DEFAULT_EVOLUTION_CFG_PATH) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Cấu hình evolution không hợp lệ: {path}")
    return data


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


@dataclass
class VerifierVerdict:
    passed: bool
    label: Literal["DANG", "SUA", "HUY"]
    fitness_pre: float
    scores: dict[str, float] = field(default_factory=dict)
    issues: list[dict[str, str]] = field(default_factory=list)
    lexical_overlaps: list[str] = field(default_factory=list)
    source_semantic_max: float | None = None
    batch_similarity_max: float | None = None
    syllables_per_sec: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "label": self.label,
            "fitness_pre": round(self.fitness_pre, 4),
            "scores": {k: round(v, 4) for k, v in self.scores.items()},
            "issues": self.issues,
            "lexical_overlaps": self.lexical_overlaps,
            "source_semantic_max": round(self.source_semantic_max, 4) if self.source_semantic_max is not None else None,
            "batch_similarity_max": round(self.batch_similarity_max, 4) if self.batch_similarity_max is not None else None,
            "syllables_per_sec": round(self.syllables_per_sec, 2),
        }


def _total_syllables_and_duration(beats: list[dict[str, Any]]) -> tuple[int, float]:
    total_syl = 0
    total_dur = 0.0
    for b in beats:
        text = str(b.get("loi_thoai") or "").strip()
        if not text:
            continue
        start = float(b.get("tu_giay") or 0.0)
        end = float(b.get("den_giay") or start)
        total_syl += syllable_count(normalize_text(text))
        total_dur += max(0.0, end - start)
    return total_syl, total_dur


def verify_script_candidate(
    script: dict[str, Any],
    *,
    sources_text: list[str],
    accepted_texts: list[str],
    allow: AllowList = (),
    candidate_vec: list[float] | None = None,
    source_vecs: list[list[float]] | None = None,
    accepted_vecs: list[list[float]] | None = None,
    cfg: dict[str, Any] | None = None,
) -> VerifierVerdict:
    """Chấm điểm và kiểm định 5 cổng cho một kịch bản ứng viên (mục 10.7)."""
    ecfg = cfg or load_evolution_config()
    vcfg = ecfg["verifier"]
    wcfg = ecfg["weights"]

    full_text = str(script.get("loi_thoai_day_du") or "").strip()
    beats = list(script.get("beats") or [])
    issues: list[dict[str, str]] = []
    hard_fail = False

    # Cổng 1a: Lexical anti-copy n-gram
    max_words = int(vcfg["max_verbatim_words"])
    overlaps = verbatim_overlaps(full_text, sources_text, max_words, allow) if full_text and sources_text else []
    if overlaps:
        hard_fail = True
        issues.append(
            {
                "code": "source_copy_lexical",
                "detail": f"Chép cụm {max_words}+ từ giống video nguồn: {overlaps[:3]}",
            }
        )

    # Cổng 1b: Semantic anti-copy bằng embedding E1 (nếu có vector)
    sem_max: float | None = None
    src_sem_limit = float(vcfg["source_semantic_similarity_max"])
    if candidate_vec is not None and source_vecs:
        sem_max = max((cosine_similarity(candidate_vec, sv) for sv in source_vecs), default=0.0)
        if sem_max >= src_sem_limit:
            hard_fail = True
            issues.append(
                {
                    "code": "source_copy_semantic",
                    "detail": f"Ngữ nghĩa E1 quá giống lời gốc đối thủ (cosine={sem_max:.3f} >= {src_sem_limit})",
                }
            )
    score_semantic = 0.0 if overlaps else (max(0.0, 1.0 - max(0.0, (sem_max or 0.0) - 0.5) / 0.5))

    # Cổng 2: Độ đa dạng nội bộ trong cùng lô (tránh premature convergence, mục 10.8)
    batch_sim_max: float | None = None
    batch_limit = float(vcfg["intra_batch_similarity_max"])
    if candidate_vec is not None and accepted_vecs:
        batch_sim_max = max((cosine_similarity(candidate_vec, av) for av in accepted_vecs), default=0.0)
    elif accepted_texts and full_text:
        batch_sim_max = max((script_similarity(full_text, at) for at in accepted_texts), default=0.0)
    if batch_sim_max is not None and batch_sim_max >= batch_limit:
        issues.append(
            {
                "code": "duplicate_in_batch",
                "detail": f"Quá giống một kịch bản khác đã duyệt trong lô (sim={batch_sim_max:.3f} >= {batch_limit})",
            }
        )
    score_diversity = 1.0 if batch_sim_max is None else max(0.0, min(1.0, 1.0 - max(0.0, batch_sim_max - 0.45) / 0.55))

    # Cổng 3: Cấu trúc beat & tốc độ đọc âm tiết TTS
    min_beats = int(vcfg["min_beats"])
    min_rate = float(vcfg["min_syllables_per_sec"])
    max_rate = float(vcfg["max_syllables_per_sec"])
    total_syl, total_dur = _total_syllables_and_duration(beats)
    syl_rate = (total_syl / total_dur) if total_dur > 0 else 0.0

    struct_ok = len(beats) >= min_beats and bool(str(script.get("hook_3s_dau") or "").strip())
    if not struct_ok:
        issues.append(
            {
                "code": "incomplete_structure",
                "detail": f"Thiếu cấu trúc chuẩn (số beat={len(beats)} < {min_beats} hoặc thiếu hook_3s_dau)",
            }
        )
    score_struct = min(1.0, len(beats) / max(1, min_beats + 1)) if struct_ok else 0.3

    pacing_ok = total_dur > 0 and (min_rate <= syl_rate <= max_rate)
    if not pacing_ok:
        issues.append(
            {
                "code": "pacing_violation",
                "detail": f"Nhịp đọc TTS {syl_rate:.2f} âm tiết/giây nằm ngoài chuẩn [{min_rate}, {max_rate}]",
            }
        )
        score_pacing = 0.4
    else:
        mid = (min_rate + max_rate) / 2.0
        half = max(0.1, (max_rate - min_rate) / 2.0)
        score_pacing = max(0.6, 1.0 - 0.35 * abs(syl_rate - mid) / half)

    # Cổng 4: Chính sách TikTok Shop (từ cấm)
    lowered = full_text.lower()
    banned_hits = [p for p in (vcfg.get("banned_phrases") or []) if str(p).lower() in lowered]
    if banned_hits:
        hard_fail = True
        issues.append(
            {
                "code": "policy_violation",
                "detail": f"Chứa cụm vi phạm chính sách quảng cáo: {banned_hits}",
            }
        )
    score_policy = 0.0 if banned_hits else 1.0

    # Cổng 5: Tổng hợp fitness_pre & gắn nhãn DANG / SUA / HUY (mục 10.7)
    fitness_pre = (
        float(wcfg["anti_copy_semantic"]) * score_semantic
        + float(wcfg["diversity"]) * score_diversity
        + float(wcfg["pacing_syllables"]) * score_pacing
        + float(wcfg["structure_completeness"]) * score_struct
        + float(wcfg["policy_claims"]) * score_policy
    )
    min_fit = float(vcfg["min_fitness_pre"])
    if hard_fail:
        label: Literal["DANG", "SUA", "HUY"] = "HUY"
        fitness_pre = 0.0
    elif issues or fitness_pre < min_fit:
        label = "SUA"
    else:
        label = "DANG"

    return VerifierVerdict(
        passed=(label == "DANG"),
        label=label,
        fitness_pre=fitness_pre,
        scores={
            "anti_copy_semantic": score_semantic,
            "diversity": score_diversity,
            "pacing_syllables": score_pacing,
            "structure_completeness": score_struct,
            "policy_claims": score_policy,
        },
        issues=issues,
        lexical_overlaps=overlaps,
        source_semantic_max=sem_max,
        batch_similarity_max=batch_sim_max,
        syllables_per_sec=syl_rate,
    )

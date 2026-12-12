"""Agent chuyên chỉnh chính tả, từ đồng âm và thuật ngữ cho lời thoại ASR (Phase 1).

Mục tiêu:
- Nhận danh sách đoạn thoại ngắn có mốc giây (sau khi tách nhạc + ASR câu ngắn).
- Gọi LLM text-only (ví dụ `qwen3.5:9b` trên Colab) để lọc lỗi chính tả tiếng Việt,
  lỗi nhận dạng số/nhiệt độ ("âm chính độ xê" -> "âm 9 độ C"), thuật ngữ Anh ("a di bi" -> "RGB",
  "ghê minh" -> "gaming"), tên sản phẩm theo caption/metadata.
- Tuyệt đối giữ nguyên mốc thời gian (`start`, `end`) và phong cách kể chuyện/khẩu ngữ của người nói.
- Xuất chuẩn `.srt` để phục vụ rà soát, sắp xếp kịch bản và lồng tiếng TTS.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from src.models.gateway import ModelGateway
from src.models.providers.base import ProviderRequest
from src.models.repair import OutputInvalid, parse_output

_WHITESPACE_RE = re.compile(r"\s+")
_REFUSAL_RE = re.compile(r"^(xin lỗi|tôi không thể|i cannot|i'm sorry|as an ai)\b", re.IGNORECASE)


class CleanedSegment(BaseModel):
    id: int = Field(..., ge=1)
    text: str


class CleanedTranscriptOutput(BaseModel):
    segments: list[CleanedSegment]


CleanerFn = Callable[[list[dict[str, Any]], dict[str, Any]], dict[int, str]]


def format_srt_timestamp(seconds: float) -> str:
    """Đổi giây thành mốc SRT `HH:MM:SS,mmm`."""
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, rem_ms = divmod(total_ms, 3_600_000)
    minutes, rem_ms = divmod(rem_ms, 60_000)
    secs, ms = divmod(rem_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def segments_to_srt(segments: list[dict[str, Any]]) -> str:
    """Xuất danh sách segment `{start, end, text}` sang chuỗi chuẩn SubRip (.srt)."""
    blocks: list[str] = []
    idx = 1
    for seg in segments:
        text = _WHITESPACE_RE.sub(" ", str(seg.get("text") or "").strip())
        if not text:
            continue
        start = float(seg.get("start") or 0.0)
        end = max(start, float(seg.get("end") or start))
        blocks.append(f"{idx}\n{format_srt_timestamp(start)} --> {format_srt_timestamp(end)}\n{text}")
        idx += 1
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _is_plausible_correction(original: str, candidate: str) -> bool:
    """Chặn mô hình trả câu rỗng, câu từ chối, hoặc viết lại quá dài/quá ngắn sai ngữ cảnh."""
    orig = _WHITESPACE_RE.sub(" ", original.strip())
    cand = _WHITESPACE_RE.sub(" ", candidate.strip())
    if not cand:
        return False
    if _REFUSAL_RE.search(cand) and not _REFUSAL_RE.search(orig):
        return False
    if not orig:
        return len(cand) <= 80
    diff = abs(len(cand) - len(orig))
    ratio = len(cand) / max(len(orig), 1)
    if diff > 25 and (ratio < 0.35 or ratio > 2.2):
        return False
    return True


def _build_cleaning_prompt(batch: list[dict[str, Any]], metadata: dict[str, Any]) -> str:
    meta_compact = {
        "caption": metadata.get("caption") or "",
        "hashtags": metadata.get("hashtags") or [],
        "creator_name": metadata.get("creator_name") or "",
    }
    payload = [{"id": item["id"], "text": item["text"]} for item in batch]
    return (
        "Bạn là biên tập viên chuyên rà soát chính tả và câu chữ cho bản gỡ băng TikTok tiếng Việt (ASR).\n"
        "Nhiệm vụ: đọc xuyên suốt mạch nói giữa các dòng liên tiếp để hiểu đúng ngữ cảnh, rồi sửa lỗi chính tả, "
        "lỗi nghe nhầm âm/thanh điệu và tên mã sản phẩm, nhưng KHÔNG làm mất giọng điệu tự nhiên của người nói.\n\n"
        "Quy tắc bắt buộc:\n"
        "1. Sửa triệt để các từ viết sai chính tả HOẶC đúng chính tả nhưng sai nghĩa do ASR nghe nhầm dấu thanh/phụ âm "
        "(ví dụ: 'giẻ của' -> 'rẻ quá', 'vỏ hàng' -> 'giỏ hàng', 'sọ lạnh' -> 'sò lạnh', 'đóng được cả đá' / 'cửa đá' -> 'đông được cả đá', "
        "'ngắm kẹp' -> 'ngàm kẹp', 'cần được hết' -> 'cân được hết', 'mua lên kem ạ' -> 'luôn anh em ạ', "
        "'cho anh em nhờ' / 'nhờn' cuối câu -> 'cho anh em nhé' / 'nhé', 'ô kê chơi' -> 'ok chưa', "
        "'đưa điện thoại' -> 'lưng điện thoại', 'giật lãng' -> 'giật lag', 'hăng chính hãng' -> 'hàng chính hãng').\n"
        "2. Chuẩn hóa số đo, nhiệt độ, mã sản phẩm, tên game và từ tiếng Anh theo ngữ cảnh caption/hashtags "
        "(ví dụ: 'ca năm mươi hai' -> 'K52', 'âm chín độ xê' -> 'âm 9 độ C', 'Genshin, Liên Quân, Battery, Free Fire' -> 'PUBG', "
        "'a di bi' -> 'RGB', 'ghê minh' -> 'gaming'). Nếu một cụm bị cắt đôi qua 2 dòng (dòng trước 'âm 9', "
        "dòng sau 'độ C'), sửa tương ứng từng dòng để ghép lại đọc liền mạch.\n"
        "3. Thêm dấu phẩy (`,`) và dấu chấm (`.`) nhẹ nhàng đúng nhịp ngắt nghỉ để đọc TTS tự nhiên hơn. "
        "GIỮ NGUYÊN khẩu ngữ, đại từ ('anh em ơi', 'mình', 'con này', 'nha', 'nhé') và thứ tự từ; không viết lại văn phong trang trọng.\n"
        "4. Giữ nguyên đúng `id` của từng dòng, không gộp dòng và không bỏ sót dòng nào.\n"
        "5. Trả về đúng JSON theo schema `{\"segments\": [{\"id\": 1, \"text\": \"...\"}]}`.\n\n"
        f"Ngữ cảnh video (để tham khảo tên sản phẩm/mã máy/thuật ngữ): {json.dumps(meta_compact, ensure_ascii=False)}\n"
        f"Danh sách câu cần lọc chính tả:\n{json.dumps(payload, ensure_ascii=False)}\n"
    )


def _call_gateway_cleaner(
    gateway: ModelGateway,
    video_id: str,
    batch: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> tuple[dict[int, str], str]:
    task_cfg = gateway.config.tasks.get("L1")
    model_key = task_cfg.model if task_cfg else next(iter(gateway.config.models))
    spec = gateway.spec(model_key)
    provider = gateway.provider(spec.provider)
    timeout_s = max(120, int(task_cfg.timeout_s if task_cfg else 180))
    max_tokens = max(1200, len(batch) * 140)
    req = ProviderRequest(
        task_id="L1",
        model=spec.model,
        prompt=_build_cleaning_prompt(batch, metadata),
        json_schema=CleanedTranscriptOutput.model_json_schema(),
        temperature=0.0,
        max_tokens=min(max_tokens, 4096),
        num_ctx=task_cfg.num_ctx if task_cfg else None,
        think=False,
        timeout_s=timeout_s,
        keep_alive=gateway.keep_alive,
        subject_ref=video_id,
    )
    resp = provider.generate(req)
    parsed = parse_output(resp.text, CleanedTranscriptOutput)
    raw_items = parsed.get("segments") if isinstance(parsed, dict) else getattr(parsed, "segments", [])
    mapping: dict[int, str] = {}
    for seg in raw_items or []:
        seg_id = seg["id"] if isinstance(seg, dict) else seg.id
        seg_text = seg["text"] if isinstance(seg, dict) else seg.text
        mapping[int(seg_id)] = _WHITESPACE_RE.sub(" ", str(seg_text).strip())
    return mapping, gateway.model_ref(model_key)


def clean_transcript_segments(
    gateway: ModelGateway,
    video_id: str,
    segments: list[dict[str, Any]],
    *,
    metadata: dict[str, Any] | None = None,
    batch_size: int = 25,
    cleaner_fn: CleanerFn | None = None,
) -> dict[str, Any]:
    """Lọc chính tả lời thoại theo từng câu ngắn; giữ nguyên mốc giây và fallback an toàn khi lỗi."""
    normalized: list[dict[str, Any]] = []
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        normalized.append(
            {
                "start": round(float(seg.get("start") or 0.0), 3),
                "end": round(float(seg.get("end") or seg.get("start") or 0.0), 3),
                "text": _WHITESPACE_RE.sub(" ", str(seg.get("text") or "").strip()),
            }
        )
    if not normalized:
        return {"segments": [], "changes": [], "model_ref": None, "status": "skipped"}

    if cleaner_fn is None and not gateway.live:
        return {"segments": normalized, "changes": [], "model_ref": None, "status": "skipped"}

    meta = metadata or {}
    indexed = [{"id": i, **seg} for i, seg in enumerate(normalized, start=1)]
    cleaned_map: dict[int, str] = {}
    model_ref: str | None = None
    failed_batches = 0

    for offset in range(0, len(indexed), max(1, batch_size)):
        batch = indexed[offset : offset + max(1, batch_size)]
        try:
            if cleaner_fn is not None:
                batch_map = cleaner_fn(batch, meta)
                model_ref = model_ref or "custom-cleaner"
            else:
                batch_map, model_ref = _call_gateway_cleaner(gateway, video_id, batch, meta)
            cleaned_map.update(batch_map)
        except (OutputInvalid, Exception) as exc:
            failed_batches += 1
            print(
                f"[Cleaner] {video_id}: lô {offset + 1}-{offset + len(batch)} lỗi ({type(exc).__name__}: {exc}), "
                "giữ nguyên bản gốc S1.",
                file=sys.stderr,
            )

    out_segments: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    for item in indexed:
        orig_text = item["text"]
        cand = cleaned_map.get(item["id"])
        if cand is not None and _is_plausible_correction(orig_text, cand):
            final_text = _WHITESPACE_RE.sub(" ", cand.strip())
        else:
            final_text = orig_text
        if final_text != orig_text:
            changes.append(
                {
                    "id": item["id"],
                    "start": item["start"],
                    "end": item["end"],
                    "before": orig_text,
                    "after": final_text,
                }
            )
        out_segments.append({"start": item["start"], "end": item["end"], "text": final_text})

    status = "ok" if failed_batches == 0 else ("partial" if cleaned_map else "failed")
    return {"segments": out_segments, "changes": changes, "model_ref": model_ref, "status": status}

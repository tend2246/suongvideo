"""Sinh tests/dry_run/model_responses/<TASK>/default.json cho `pipeline run --dry-run` (D-034).

TẤT CẢ LÀ DỮ LIỆU GIẢ: lời, cảnh, điểm đều do người viết tay cho chạy thử, không phải đầu ra của model thật,
không phải dữ liệu của sản phẩm hay video thật. Chạy lại: `uv run python scripts/gen_dry_run_responses.py`.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.evaluation.profile import build_eval_profile

OUT = Path(__file__).resolve().parents[1] / "tests" / "dry_run" / "model_responses"
NOTE = "DỮ LIỆU GIẢ cho chạy thử pipeline (D-034): không phải đầu ra của model thật"
EVIDENCE = "0–3s: người quay cận cảnh tay cầm máy rồi kẹp thiết bị làm mát vào lưng điện thoại"


def write(task: str, responses: list[object], **extra: object) -> None:
    d = OUT / task
    d.mkdir(parents=True, exist_ok=True)
    body = {"_note": NOTE, "responses": responses, **extra}
    (d / "default.json").write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    profile = build_eval_profile("dien_tu", profile_id="pilot_dien_tu", status="preset")
    write(
        "S1",
        [
            {
                "segments": [
                    {"start": 0.0, "end": 3.0, "text": "nóng máy thì kẹp thiết bị làm mát lên lưng"},
                    {"start": 3.0, "end": 7.0, "text": "chạy ứng dụng nặng mà máy vẫn êm"},
                    {"start": 7.0, "end": 9.0, "text": "xem giỏ hàng nhé"},
                ]
            }
        ],
    )
    write(
        "V3",
        [
            {
                "a5": 2,
                "a6": 1,
                "c2": 2,
                "confidence": 0.8,
                "scenes": [
                    {
                        "index": 0,
                        "mo_ta": "Cận cảnh tay cầm điện thoại",
                        "loai_canh": "can",
                        "san_pham_xuat_hien": False,
                        "visual_hook": "Cận cảnh tay cầm máy gây tò mò",
                    },
                    {
                        "index": 1,
                        "mo_ta": "Kẹp thiết bị vào lưng máy",
                        "loai_canh": "can",
                        "san_pham_xuat_hien": True,
                        "visual_hook": None,
                    },
                ],
            }
        ],
    )
    features = {
        "video_id": "",
        "schema_version": "j8a-v1",
        "sample_role": "product_lookup",
        "hook_type": "neu_van_de",
        "hook_dien_giai": "Mở bằng cảnh máy nóng rồi lộ thiết bị làm mát",
        "lo_san_pham_giay": 3.0,
        "format": "demo_dung_thu",
        "kieu_loi": "voiceover",
        "do_dai_giay": None,
        "so_canh": None,
        "asl_giay": None,
        "cta_type": "truc_tiep",
        "cta_giay": 7.0,
        "nhac_gia": False,
        "nhac_khuyen_mai": False,
        "chu_tren_man_hinh": True,
        "claims": [{"tom_luoc": "Làm mát máy khi dùng nặng", "claim_type": "cong_dung", "giay": 4.0}],
        "video_ai": False,
        "storyboard": [
            {
                "tu_giay": 0.0,
                "den_giay": 3.0,
                "loai_canh": "can",
                "hanh_dong": "Tay cầm máy đang nóng",
                "san_pham_hien": False,
                "chu_tren_man_hinh": "Nêu vấn đề",
                "kieu_chu": "tieu_de",
                "chuyen_canh": "cat",
                "nhip_nhac": "nhanh",
            },
            {
                "tu_giay": 3.0,
                "den_giay": 9.0,
                "loai_canh": "can",
                "hanh_dong": "Kẹp thiết bị vào lưng máy",
                "san_pham_hien": True,
                "chu_tren_man_hinh": None,
                "kieu_chu": "khong",
                "chuyen_canh": "zoom",
                "nhip_nhac": "nhanh",
            },
        ],
        "kich_ban_dien_giai": [
            {"phan": "hook", "tu_giay": 0.0, "den_giay": 3.0, "y_chinh": "Nêu vấn đề máy nóng"},
            {"phan": "body", "tu_giay": 3.0, "den_giay": 7.0, "y_chinh": "Gắn thiết bị và máy mát hơn"},
            {"phan": "cta", "tu_giay": 7.0, "den_giay": 9.0, "y_chinh": "Mời xem giỏ hàng"},
        ],
        "nhac_mood": "sôi động",
        "storyboard_source": "media",
        "transcript_has_timestamps": True,
        "keyframe_count": 4,
        "d1_raw_ref": "",
        "confidence": 0.8,
    }
    scores = {c.id: {"score": 2, "evidence": EVIDENCE, "by": "llm"} for c in profile.criteria}
    write("L2", [{"features": features, "eval": {"scores": scores, "deductions": []}}])
    write(
        "L5",
        [
            {
                "format_family": "demo_dung_thu",
                "recommended_pipeline": "real_footage",
                "hook": {
                    "pattern": "neu_van_de",
                    "purpose": "nêu vấn đề máy nóng rồi lộ sản phẩm",
                    "target_duration_sec": [1.5, 3.0],
                    "spoken_hook_required": True,
                },
                "body": {
                    "sequence": ["lap_san_pham", "ket_qua", "khuyen_khich"],
                    "proof_requirements": ["thao tác kẹp thiết bị vào lưng máy"],
                    "objection_targets": [],
                },
                "voiceover": {"style": "casual_review", "tone": "tu_nhien", "speech_density": "medium"},
                "pacing": {"target_asl_sec": [2.0, 4.0], "cut_density": "medium"},
                "cta": {"type": "truc_tiep", "placement": "final_segment"},
                "transfer_notes": ["giữ nhịp mở bằng vấn đề rồi lộ sản phẩm ở giây thứ ba"],
                "do_not_copy": ["lời thoại gốc", "hình ảnh gốc"],
                "confidence": 0.8,
            }
        ],
    )
    write(
        "L6",
        [
            {
                "slots": [
                    {"slot_id": 1, "clip_id": "fake_c_hook", "visual_action": "cảnh mở đầu"},
                    {"slot_id": 2, "clip_id": "fake_c_demo", "visual_action": "thao tác gắn"},
                    {"slot_id": 3, "clip_id": "fake_c_demo_b", "visual_action": "cận cảnh"},
                    {"slot_id": 4, "clip_id": "fake_c_demo_c", "visual_action": "thao tác thêm"},
                    {"slot_id": 5, "clip_id": "fake_c_cta", "visual_action": "chỉ giỏ hàng"},
                ]
            }
        ],
    )
    write(
        "L7",
        [
            {
                "slots": [
                    {
                        "slot_id": 1,
                        "voiceover_vi": "Điện thoại nóng ran khi chơi game thì sao đây nhỉ",
                        "claim_refs": [],
                        "caption_highlight": None,
                    },
                    {
                        "slot_id": 2,
                        "voiceover_vi": "Kẹp thiết bị này vào lưng máy là xong ngay rất nhanh gọn đó",
                        "claim_refs": [],
                        "caption_highlight": None,
                    },
                    {
                        "slot_id": 3,
                        "voiceover_vi": "Dùng một lúc thấy máy êm hơn hẳn, chơi game thoải mái đó bạn",
                        "claim_refs": [],
                        "caption_highlight": None,
                    },
                    {
                        "slot_id": 4,
                        "voiceover_vi": "Dùng thử mới thấy tiện, mang theo đi đâu cũng gọn nhẹ đó bạn",
                        "claim_refs": [],
                        "caption_highlight": None,
                    },
                    {
                        "slot_id": 5,
                        "voiceover_vi": "Chạm vào giỏ hàng góc dưới để rinh về nhé bạn",
                        "claim_refs": [],
                        "caption_highlight": None,
                    },
                ]
            }
        ],
    )
    crit = {c.id: {"score": 2, "evidence": EVIDENCE} for c in profile.criteria}
    write(
        "L8",
        [
            {
                "criteria": crit,
                "visual_audio_alignment": 8.0,
                "naturalness_pacing": 8.0,
                "weak_slots": [],
                "g7_suspect": False,
            }
        ],
    )
    write(
        "L9",
        [
            {
                "slot": {
                    "slot_id": 2,
                    "voiceover_vi": "Kẹp thiết bị này vào lưng máy là xong ngay rất nhanh gọn đó",
                    "claim_refs": [],
                }
            }
        ],
    )
    write("L10", [{"violations": [], "review_required": False}])


if __name__ == "__main__":
    main()

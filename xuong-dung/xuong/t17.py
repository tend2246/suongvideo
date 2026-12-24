"""Dựng bản nháp từ các lớp gốc. Không ghi vào bản sửa, lịch sử xuất hoặc hàng chờ đăng."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from xuong.kho import GOC_APP, Kho, KhoLoi

ROOT = GOC_APP.parent
KHOA_DUNG = threading.Lock()


class YeuCau(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    mau: str
    quyen: Literal["owned", "shop_owned", "licensed"]
    nguon: str = Field(min_length=1, max_length=256)


def cac_mau() -> list[str]:
    path = ROOT / "configs/effects_templates.yaml"
    return list(yaml.safe_load(path.read_text(encoding="utf8"))) if path.is_file() else []


def danh_sach(kho: Kho, ma: str) -> dict[str, Any]:
    loc = kho.thu_muc(ma) / "t17"
    files = sorted(loc.glob("*/ban.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return {
        "mau": cac_mau(),
        "ban": [json.loads(p.read_bytes()) for p in files if (p.parent / "preview.mp4").is_file()],
    }


def dung(kho: Kho, ma: str, yc: YeuCau) -> dict[str, Any]:
    if kho.du_an(ma)["plan"] != "A" or yc.mau not in cac_mau():
        raise KhoLoi("Chọn dự án Plan A và mẫu T17 hợp lệ.")
    if not KHOA_DUNG.acquire(blocking=False):
        raise KhoLoi("T17 đang dựng video khác. Vui lòng thử lại sau.")
    try:
        with tempfile.TemporaryDirectory(prefix=".t17-", dir=kho.goc) as tmp:
            return _dung(kho, ma, yc, Path(tmp))
    except (OSError, subprocess.SubprocessError) as exc:
        raise KhoLoi(f"Không dựng được T17. Kiểm tra FFmpeg và chạy lại CAI_DAT.bat. {exc}") from exc
    finally:
        KHOA_DUNG.release()


def _dung(kho: Kho, ma: str, yc: YeuCau, tmp: Path) -> dict[str, Any]:
    folder = kho.thu_muc(ma)
    goc = (folder / "goc").resolve()
    goi, out = tmp / "goi.zip", tmp / "ket_qua"
    # Use the original manifest, not the UI view enriched with publishing reminders.
    with zipfile.ZipFile(goi, "w") as z:
        for path in [goc / "du_an.json", *sorted((goc / "lop").iterdir())]:
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(goc):
                raise KhoLoi("Lớp gốc không hợp lệ.")
            z.write(path, path.relative_to(goc).as_posix())
    with goi.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    ho_so = {"rights_status": yc.quyen, "evidence_ref": yc.nguon, "sha256": sha}
    (tmp / "goi.zip.rights.json").write_text(json.dumps(ho_so), encoding="utf8")
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "src.production.effects",
        "effects",
        "apply",
        "--input",
        str(goi),
        "--template",
        yc.mau,
        "--out-dir",
        str(out),
    ]
    proc = subprocess.run(cmd, check=False, cwd=ROOT, capture_output=True, timeout=3600)
    if not (out / "summary.json").is_file():
        raise KhoLoi("Không khởi động được T17. Kiểm tra mã nguồn toàn repo và chạy lại CAI_DAT.bat.")
    item = json.loads((out / "summary.json").read_bytes())["items"][0]
    if (
        proc.returncode != 3
        or item["status"] != "review"
        or not item.get("coverage", {}).get("complete")
        or not (out / "preview.mp4").is_file()
    ):
        raise KhoLoi(item.get("reason") or "Bản T17 không đạt kiểm tra.")
    ban = {
        "id": uuid.uuid4().hex,
        "mau": yc.mau,
        "coverage": item["coverage"],
        "canh_bao": item["light_review_seconds"],
        "phu_de_tao_lai": item["rebuilt_captions"],
    }
    (out / "ban.json").write_text(json.dumps(ban), encoding="utf8")
    (out / "goi.zip.rights.json").write_text(json.dumps(ho_so), encoding="utf8")
    with kho.khoa:
        if kho.thu_muc(ma) != folder:
            raise KhoLoi("Dự án đã thay đổi trong khi dựng.")
        dest = folder / "t17"
        dest.mkdir(exist_ok=True)
        out.rename(dest / ban["id"])
    return ban

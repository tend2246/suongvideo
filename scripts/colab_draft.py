"""Chạy trên Google Colab: video đã tải từ máy nhà (ZIP trên Drive) → kịch bản + kho cảnh → MP4 nháp (D-062).

Máy nhà chạy `make footage-download` (tải + đẩy ZIP lên `suongvideo/footage/`). Script này không tải gì từ TikTok.
Kết quả và trạng thái (database, kịch bản) lưu ở `suongvideo/out/<product>/` trên Drive để phiên Colab sau dùng lại.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from prepare_colab_bundle import _collect_videos, _sync_db_for_videos  # noqa: E402

Runner = Callable[[Sequence[str]], int]


class StepFailed(RuntimeError):
    pass


def run_command(cmd: Sequence[str]) -> int:
    return subprocess.run(list(cmd), cwd=REPO_ROOT, check=False).returncode


def _step(runner: Runner, title: str, cmd: Sequence[str]) -> None:
    print(f"\n===== {title}\n$ {' '.join(cmd)}", flush=True)
    rc = runner(cmd)
    if rc != 0:
        raise StepFailed(f"Bước '{title}' lỗi (mã {rc}). Xem các dòng ngay phía trên.")


def _copy_if_exists(src: Path, dst: Path) -> None:
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _read_scripts(path: Path) -> list[dict[str, str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("scripts") or [])


def run_pipeline(args: argparse.Namespace, runner: Runner) -> int:
    product = args.product
    channel = args.channel.strip().lstrip("@")
    archive = args.drive_dir / "footage" / f"footage_{product}.zip"
    if not archive.is_file():
        print(f"Dừng: chưa có {archive}. Ở máy của bạn chạy `make footage-download ...` rồi đợi Drive đồng bộ xong.")
        return 2

    work = args.work_root / product
    assets_dir = work / "assets"
    footage_dir = assets_dir / product / channel
    footage_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(footage_dir)

    out = args.drive_dir / "out" / product
    state = out / "state"
    inspect_db, footage_db = work / "inspect.db", work / "footage.db"
    for db in (inspect_db, footage_db):
        if not db.exists():
            _copy_if_exists(state / db.name, db)

    scripts_dir = work / "scripts"
    scripts_json = scripts_dir / "latest.json"
    if args.scripts_json is not None:  # kịch bản từ nơi khác (vòng tiến hóa, D-065): luôn lấy bản mới
        _copy_if_exists(args.scripts_json, scripts_json)
    for name in ("latest.json", "latest.md"):
        if not (scripts_dir / name).exists():
            _copy_if_exists(out / "scripts" / name, scripts_dir / name)

    if args.new_scripts or not scripts_json.is_file():
        cache = work / "cache"
        shutil.rmtree(cache, ignore_errors=True)
        _sync_db_for_videos(inspect_db, _collect_videos(footage_dir, cache))
        trend_dir = work / "trend"
        try:
            _step(
                runner,
                "Nghe lời thoại và phân tích từng video",
                ["make", "inspect", f"DB={inspect_db}", f"CACHE_DIR={cache}", f"SRT_DIR={work / 'srt'}", "LIMIT=200"],
            )
        finally:
            _copy_if_exists(inspect_db, state / inspect_db.name)
        _step(runner, "Phân tích xu hướng", ["make", "trend-analyze", f"DB={inspect_db}", f"TREND_OUT={trend_dir}"])
        _step(
            runner,
            "Viết kịch bản",
            [
                "make",
                "trend-scripts",
                f"DB={inspect_db}",
                f"TREND_JSON={trend_dir / 'latest.json'}",
                f"SCRIPTS_OUT={scripts_dir}",
                f"PRODUCT_NOTE={args.product_note}",
            ],
        )
        for name in ("latest.json", "latest.md"):
            _copy_if_exists(scripts_dir / name, out / "scripts" / name)
        _copy_if_exists(trend_dir / "latest.md", out / "scripts" / "xu_huong.md")
    else:
        print(f"Dùng lại kịch bản đã có trong {out / 'scripts'} (tick KICH_BAN_MOI để viết lại).")

    try:
        _step(
            runner,
            "Cắt cảnh, bỏ cảnh có mặt người",
            [
                "uv", "run", "python", "-X", "utf8", "-m", "src.orchestrator", "assets", "fetch",
                "--index-only", "--live", "--allow-trial",
                "--db", str(footage_db), "--assets-dir", str(assets_dir), "--product-id", product,
                "--channel", channel, "--permission", args.permission,
            ],
        )  # fmt: skip
    finally:
        _copy_if_exists(footage_db, state / footage_db.name)

    scripts = _read_scripts(scripts_json)
    ids = [s.strip() for s in args.kb.split(",") if s.strip()]
    if not ids:
        ids = [s["script_id"] for s in scripts if s.get("status") == "DANG"][: args.videos]
    if not ids:
        labels = ", ".join(f"{s.get('script_id')}={s.get('status')}" for s in scripts) or "không có kịch bản nào"
        print(f"Không có kịch bản nào nhãn DANG ({labels}). Đọc {out / 'scripts' / 'latest.md'},")
        print("rồi điền mã kịch bản SUA bạn thấy ổn vào ô KICH_BAN, hoặc tick KICH_BAN_MOI để viết lại.")
        return 1

    videos_dir = work / "videos"
    for sid in ids:
        before = set(videos_dir.glob(f"{sid}_*/final.mp4"))
        cmd = [
            "make", "video", f"DB={footage_db}", f"PRODUCT={product}", f"KB={sid}", f"SCRIPTS_OUT={scripts_dir}",
            f"GIONG={args.voice}", f"VIDEO_OUT={videos_dir}", f"REVIEW={1 if args.review else ''}",
        ]  # fmt: skip
        _step(runner, f"Dựng video {sid}", cmd)
        for final in sorted(set(videos_dir.glob(f"{sid}_*/final.mp4")) - before):
            dest = out / "videos" / f"{final.parent.name}.mp4"
            _copy_if_exists(final, dest)
            print(f"Video nằm ở: {dest}")
    return 0


def main(argv: Sequence[str] | None = None, *, runner: Runner = run_command) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--drive-dir", type=Path, default=Path("/content/drive/MyDrive/suongvideo"))
    p.add_argument("--work-root", type=Path, default=Path("/content/svf_work"))
    p.add_argument("--product", required=True)
    p.add_argument("--channel", required=True)
    p.add_argument("--permission", required=True)
    p.add_argument("--product-note", default="")
    p.add_argument("--videos", type=int, default=3, help="số video dựng từ các kịch bản DANG đầu tiên")
    p.add_argument("--kb", default="", help="mã kịch bản muốn dựng, cách nhau bằng dấu phẩy")
    p.add_argument("--voice", default="Hải Đăng")
    p.add_argument("--review", action="store_true", help="dùng cả cảnh đang ở trạng thái review")
    p.add_argument("--scripts-json", type=Path, default=None, help="dựng từ file kịch bản này thay vì tự viết")
    p.add_argument("--new-scripts", action="store_true", help="viết lại kịch bản dù đã có")
    args = p.parse_args(argv)
    try:
        return run_pipeline(args, runner)
    except StepFailed as exc:
        print(f"Dừng: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

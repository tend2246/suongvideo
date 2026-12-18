"""Chạy trên Google Colab: toàn bộ vòng tiến hóa video, mỗi lần chạy tự biết đang ở bước nào (D-065).

- Chưa có gì: lập thế hệ 1 từ công thức gen trội, viết 10 kịch bản, dựng video.
- Có `--results`: ghi lượt xem và số đơn của video đã đăng, rồi tìm gen mới từ video thắng bất thường (D-064).
- Có `--new-generation`: lai và đột biến từ video thắng để ra thế hệ sau, viết kịch bản, dựng video.
- Chạy lại sau khi đứt phiên: bỏ qua kịch bản đã viết và video đã dựng.

Trên Drive: trạng thái ở `suongvideo/out/evolution/<product>/the_he_<N>/`, video ở `suongvideo/out/<product>/videos/`.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.evolution import generation as gen_mod  # noqa: E402

Runner = Callable[[Sequence[str]], int]
Writer = Callable[[list[dict[str, Any]], str, str, Path], None]
RESULT_FIELDS = ["the_he", "video_id", "file", "luot_xem", "don_hang"]


class StepFailed(RuntimeError):
    pass


def run_command(cmd: Sequence[str]) -> int:
    return subprocess.run(list(cmd), cwd=REPO_ROOT, check=False).returncode


def _generations(evo: Path) -> list[int]:
    found = [int(p.parent.name.removeprefix("the_he_")) for p in evo.glob("the_he_*/genomes.json")]
    return sorted(found)


def _genomes(folder: Path) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((folder / "genomes.json").read_text(encoding="utf-8"))
    return data


def read_results(folder: Path) -> dict[str, tuple[int, int]]:
    path = folder / "ket_qua.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {r["video_id"]: (int(r["luot_xem"]), int(r["don_hang"])) for r in csv.DictReader(fh)}


def _video_of(videos: Path, sid: str) -> Path | None:
    found = sorted(videos.glob(f"{sid}_*.mp4"))
    return found[-1] if found else None


def _record(evo: Path, videos: Path, text: str) -> list[int]:
    """Ghi chuỗi `G1V01 12000 40; G1V02 ...` vào ket_qua.csv của từng thế hệ; trả về các thế hệ có số liệu mới."""
    known = {x["script_id"]: n for n in _generations(evo) for x in _genomes(evo / f"the_he_{n}")}
    new: dict[int, dict[str, tuple[int, int]]] = {}
    for item in filter(None, (s.strip() for s in text.split(";"))):
        parts = item.split()
        if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
            raise StepFailed(f"Ô KET_QUA: '{item}' chưa đúng. Mỗi video ghi: mã lượt_xem số_đơn, ví dụ G1V01 12000 8")
        sid = parts[0].upper()
        if sid not in known:
            raise StepFailed(f"Ô KET_QUA: không có video nào mã {sid}")
        new.setdefault(known[sid], {})[sid] = (int(parts[1]), int(parts[2]))
    for n, rows in new.items():
        folder = evo / f"the_he_{n}"
        merged = {**read_results(folder), **rows}
        with (folder / "ket_qua.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(RESULT_FIELDS)
            for sid, (views, orders) in sorted(merged.items()):
                video = _video_of(videos, sid)
                rel = os.path.relpath(video, folder) if video else ""
                writer.writerow([n, sid, rel, views, orders])
    return sorted(new)


def _measured(evo: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for n in _generations(evo):
        results = read_results(evo / f"the_he_{n}")
        for genome in _genomes(evo / f"the_he_{n}"):
            if genome["script_id"] in results:
                views, orders = results[genome["script_id"]]
                out.append({**genome, "luot_xem": views, "don_hang": orders})
    return out


def _approved(evo: Path, new: str) -> list[str]:
    path = evo / "gen_da_duyet.txt"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    for item in filter(None, (s.strip() for s in new.split(";"))):
        if item not in lines:
            lines.append(item)
    if new.strip():
        evo.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def _facts(evo: Path, name: str, facts: str) -> tuple[str, str]:
    path = evo / "san_pham.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    name = name.strip() or saved.get("ten", "")
    facts = facts.strip() or saved.get("thong_tin", "")
    if not name or not facts:
        raise StepFailed("Điền ô TEN_SAN_PHAM và THONG_TIN trước: kịch bản chỉ được nói những gì bạn ghi ở đó.")
    evo.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ten": name, "thong_tin": facts}, ensure_ascii=False, indent=2), encoding="utf-8")
    return name, facts


def live_writer(args: argparse.Namespace) -> Writer:
    def write(genomes: list[dict[str, Any]], product: str, facts: str, out: Path) -> None:
        from src.core.db import open_db
        from src.models.cli import block_paid_calls
        from src.models.config import load_models_config
        from src.models.gateway import ModelGateway

        args.work_root.mkdir(parents=True, exist_ok=True)
        db = args.work_root / "evolution.db"
        learned = args.drive_dir / "out" / "gen" / "state" / "factory.db"
        if learned.is_file():  # lời thoại video học, chỉ để kiểm chống chép
            shutil.copy2(learned, db)
        with closing(open_db(db)) as conn:
            gateway = ModelGateway(load_models_config(), conn, live=True, allow_trial=True, cost_guard=block_paid_calls)
            result = gen_mod.write_scripts(conn, gateway, genomes, product, facts, out)
        for sid, err in result["errors"].items():
            print(f"Không viết được {sid}: {err}", flush=True)
        if not result["scripts"]:
            raise StepFailed("Model không viết được kịch bản nào, xem các dòng phía trên.")

    return write


def run(args: argparse.Namespace, *, writer: Writer, runner: Runner) -> None:
    out = args.drive_dir / "out"
    evo = out / "evolution" / args.product
    videos = out / args.product / "videos"
    approved = _approved(evo, args.approve)

    if args.results.strip():
        for n in _record(evo, videos, args.results):
            folder = evo / f"the_he_{n}"
            print(f"\n===== Đã ghi kết quả thế hệ {n}. Tìm gen mới từ video thắng bất thường", flush=True)
            cmd = [
                "uv", "run", "python", "-X", "utf8", "-m", "src.evolution.gene_discovery", "--live", "--allow-trial",
                "--csv", str(folder / "ket_qua.csv"), "--generation", str(n), "--out", str(folder),
                "--db", str(args.work_root / "discovery.db"),
            ]  # fmt: skip
            args.work_root.mkdir(parents=True, exist_ok=True)
            if runner(cmd) != 0:
                print("Bước tìm gen mới bị lỗi, bỏ qua. Kết quả của bạn đã lưu.", flush=True)

    gens = _generations(evo)
    if not gens or args.new_generation:
        number = gens[-1] + 1 if gens else 1
        cfg = gen_mod.generation_cfg()
        if gens and not read_results(evo / f"the_he_{gens[-1]}"):
            raise StepFailed(
                f"Chưa có kết quả nào của thế hệ {gens[-1]}. Đăng video, điền ô KET_QUA (cần ít nhất 2 video) "
                "rồi mới tạo thế hệ sau. Nếu vừa tạo xong thì bỏ tick TAO_THE_HE_MOI."
            )
        _facts(evo, args.product_name, args.facts)
        try:
            genomes = gen_mod.plan_next(number, _measured(evo), approved, cfg) if gens else gen_mod.plan_first(cfg)
        except gen_mod.GenerationError as exc:
            raise StepFailed(str(exc)) from exc
        folder = evo / f"the_he_{number}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "genomes.json").write_text(json.dumps(genomes, ensure_ascii=False, indent=2), encoding="utf-8")
        gens.append(number)

    folder = evo / f"the_he_{gens[-1]}"
    scripts_json = folder / "latest.json"
    if not scripts_json.is_file():
        name, facts = _facts(evo, args.product_name, args.facts)
        print(f"\n===== Viết kịch bản thế hệ {gens[-1]}", flush=True)
        writer(_genomes(folder), name, facts, folder)

    scripts = json.loads(scripts_json.read_text(encoding="utf-8"))["scripts"]
    todo = [s["script_id"] for s in scripts if s["status"] != "HUY" and _video_of(videos, s["script_id"]) is None]
    if todo:
        print(f"\n===== Dựng {len(todo)} video: {', '.join(todo)}", flush=True)
        cmd = [
            "python3", "scripts/colab_draft.py", "--product", args.product, "--channel", args.channel,
            "--permission", args.permission, "--voice", args.voice, "--kb", ",".join(todo),
            "--scripts-json", str(scripts_json), "--review",
            "--drive-dir", str(args.drive_dir), "--work-root", str(args.work_root),
        ]  # fmt: skip
        rc = runner(cmd)
        left = [sid for sid in todo if _video_of(videos, sid) is None]
        if rc != 0 or left:
            raise StepFailed(
                f"Chưa dựng được {', '.join(left)}. Xem lỗi phía trên rồi Run all lại, video đã dựng được giữ."
            )

    ready = [s["script_id"] for s in scripts if _video_of(videos, s["script_id"])]
    blocked = [s["script_id"] for s in scripts if s["status"] == "HUY"]
    print(f"\n===== Thế hệ {gens[-1]}: {len(ready)} video sẵn sàng để xem và đăng")
    print(f"Video: Drive > suongvideo/out/{args.product}/videos/")
    print(f"Lời kịch bản: Drive > suongvideo/out/evolution/{args.product}/the_he_{gens[-1]}/latest.md")
    if blocked:
        print(f"Bị loại, không dựng (bịa số, chép lời hoặc từ cấm): {', '.join(blocked)}")
    proposals = sorted(evo.glob("the_he_*/de_xuat_gen_the_he_*.md"))
    if proposals:
        print(f"Đề xuất gen mới chờ bạn duyệt:\n{proposals[-1].read_text(encoding='utf-8')}")


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--drive-dir", type=Path, default=Path("/content/drive/MyDrive/suongvideo"))
    p.add_argument("--work-root", type=Path, default=Path("/content/svf_work"))
    p.add_argument("--product", default="tainghe")
    p.add_argument("--product-name", default="")
    p.add_argument("--facts", default="", help="thông tin được phép nói, cách nhau bằng ;")
    p.add_argument("--channel", required=True)
    p.add_argument("--permission", required=True)
    p.add_argument("--voice", default="Hải Đăng")
    p.add_argument("--results", default="", help="ví dụ: G1V01 12000 40; G1V02 9000 18")
    p.add_argument("--new-generation", action="store_true")
    p.add_argument("--approve", default="", help="gen đề xuất bạn duyệt, cách nhau bằng ;")
    args = p.parse_args(argv)
    try:
        run(args, writer=live_writer(args), runner=run_command)
    except StepFailed as exc:
        print(f"Dừng: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

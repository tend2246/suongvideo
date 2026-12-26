"""Tạo dự án OpenReel và xuất MP4 trong kho riêng, không tác động trạng thái duyệt."""

import argparse
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from xuong import oreel
from xuong.kho import GOC_APP, Kho
from xuong.media import thong_tin


def add_storm(project: dict, files: list, folder: Path) -> None:
    from xuong.weather import generate

    tracks = project["timeline"]["tracks"]
    video = next(t for t in tracks if t["type"] == "video")
    duration = project["timeline"]["duration"]
    generate(folder, duration, [c["startTime"] for c in video["clips"]])
    for clip in video["clips"]:
        clip["effects"] = [
            {"id": oreel._id(), "type": kind, "enabled": True, "params": {"value": value}}
            for kind, value in [("brightness", -0.10), ("contrast", 1.07), ("saturation", 0.92)]
        ]
    captions = {t["id"] for t in tracks if t["role"] == "captions"}
    for sub in project["textClips"]:
        if sub["trackId"] in captions:
            sub["style"].update(fontSize=round(project["settings"]["height"] * 51 / 1920), strokeColor="#071125")
    media = oreel._Du_An(folder, {})
    for file, name, kind in [("rain.mp4", "Mưa và sét", "video"), ("storm.wav", "Mưa và tiếng sấm", "audio")]:
        track = oreel._track(name, kind, "general")
        mid, _ = media.them_media(file, name, kind)
        clip = oreel._clip(mid, track["id"], 0, duration)
        if kind == "video":
            clip.update(blendMode="screen", volume=0)
            tracks.insert(tracks.index(video), track)
        else:
            clip["volume"] = 0.78
            tracks.append(track)
        track["clips"].append(clip)
    project["mediaLibrary"]["items"].extend(media.media)
    files.extend(media.tep)


def export(source: Path, style: str, project_only: bool) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        store = Kho(folder / "kho")
        key = store.nhan_goi(source)
        data = store.du_an(key)
        if data["plan"] not in ("A", "B"):
            raise ValueError("Cần ZIP tách lớp Plan A hoặc B.")
        project, files = oreel.dung_project(store.thu_muc(key) / "goc", data, oreel._id())
        oreel.dung_tu_dong(project, style)
        if style == "storm":
            print("Đang tạo mưa và tiếng sấm…", flush=True)
            add_storm(project, files, folder)
        dest = GOC_APP / "kho" / "AutoEdit" / f"{key}-{style}-{datetime.now():%Y%m%d-%H%M%S-%f}"
        dest.mkdir(parents=True, exist_ok=False)
        pack = oreel.dong_goi(project, files, dest / "project.oreel")
        print("Dự án", pack, flush=True)
    if project_only:
        return pack
    temp = dest / "video.part.mp4"
    subprocess.run(["node", str(GOC_APP / "editor" / "render.cjs"), str(pack), str(temp)], check=True, timeout=1800)
    info = thong_tin(temp)
    settings = project["settings"]
    if (info["rong"], info["cao"]) != (settings["width"], settings["height"]) or abs(
        info["dai"] - data["thoi_luong"]
    ) > 0.15:
        raise ValueError("Sai kích thước hoặc thời lượng bản xuất.")
    if (style == "storm" or any(c.get("giong") for c in data["canh"])) and not info["co_tieng"]:
        raise ValueError("Thiếu âm thanh trong bản xuất.")
    return temp.rename(dest / "video.mp4")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--mau", choices=("storm", "shop", "nhe"), default="storm")
    parser.add_argument("--chi-du-an", action="store_true")
    args = parser.parse_args()
    for tool in ("ffprobe", "ffmpeg"):
        if not shutil.which(tool):
            parser.error(f"Thiếu {tool}. Cài Gyan.FFmpeg và mở lại PowerShell.")
    if not args.chi_du_an and (not shutil.which("node") or not (GOC_APP / "editor_dist/index.html").is_file()):
        parser.error("Thiếu Node.js hoặc OpenReel. Chạy CAI_DAT.bat.")
    print("Đã tạo", export(args.zip, args.mau, args.chi_du_an))


if __name__ == "__main__":
    main()

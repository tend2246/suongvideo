"""Lấy OpenReel đúng phiên bản đã thử, gắn cầu nối của Xưởng Dựng rồi build vào editor_dist/.

python editor/va.py            # lấy mã nguồn (nếu chưa có), vá, build
python editor/va.py --chi-va   # chỉ vá, không build
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
NGUON = GOC / "editor_src"
DICH = GOC / "editor_dist"
REPO = "https://github.com/Augani/openreel-video.git"
COMMIT = "a245e661f4a674e490667861df5f06419abb5d37"
PNPM = ["npx", "-y", "pnpm@11.7.0"]

# (file, đoạn gốc, đoạn thay). Mỗi đoạn phải xuất hiện đúng một lần, không thì dừng để người sửa xem lại.
VA = [
    ("apps/web/src/main.tsx", 'import React from "react";\n', 'import "./xuong/truoc";\nimport React from "react";\n'),
    ("apps/web/src/main.tsx", "const root = document.getElementById(\"root\")!;\n",
     "const root = document.getElementById(\"root\")!;\nif (!blocked) void import(\"./xuong/cau_noi\");\n"),
    ("apps/web/src/services/export-runner.ts",
     "function triggerAnchorDownload(data: Blob, filename: string, onRelease?: () => void): void {\n",
     ("type XuongXuat = (tep: Blob, ten: string, xong?: () => void) => boolean;\n"
     "const xuongXuat = () => (window as unknown as { __xuongXuat?: XuongXuat }).__xuongXuat;\n\n"
     "function triggerAnchorDownload(data: Blob, filename: string, onRelease?: () => void): void {\n"
     "  if (xuongXuat()?.(data, filename, onRelease)) return;\n")),
    ("apps/web/src/services/export-runner.ts",
     '  const ext = filename.split(".").pop() || "mp4";\n  if (options?.delivery === "download")',
     ('  const ext = filename.split(".").pop() || "mp4";\n'
     '  if (options?.delivery === "download" || (xuongXuat() && /^(mp4|mov)$/i.test(ext)))')),
    # Hình và giọng của một cảnh là hai file khác nhau nên OpenReel không tự coi là cặp hình–tiếng. Nối chúng theo
    # `metadata.xuongCanh` và phần thời gian chồng nhau: dời, cắt, xóa cảnh thì giọng đi cùng. Tắt nút mắt xích để sửa riêng.
    ("apps/web/src/utils/linked-timeline-selection.ts",
     "      selected.add(partner.clip.id);\n",
     ("      selected.add(partner.clip.id);\n"
      "    const canh = clip.metadata?.xuongCanh;\n"
      "    if (canh === undefined) continue;\n"
      "    for (const other of byId.values())\n"
      "      if (other.metadata?.xuongCanh === canh && other.trackId !== clip.trackId &&\n"
      "        other.startTime < clip.startTime + clip.duration - 0.01 && clip.startTime < other.startTime + other.duration - 0.01)\n"
      "        selected.add(other.id);\n")),
    # Xóa cảnh thì phụ đề gắn với cảnh đó cũng xóa theo, không nằm lại trên nền đen. Ba chỗ gọi: nút trên thanh công cụ,
    # phím Delete, và lệnh xóa khép khoảng trống (tính trong cùng một kế hoạch để bị chặn thì không mất gì).
    ("apps/web/src/services/linked-timeline-edit.ts", 'import { EditingSession } from "./agent/editing-session";\n',
     'import { EditingSession } from "./agent/editing-session";\nimport { kemPhuDe } from "../xuong/phu_de";\n'),
    ("apps/web/src/services/linked-timeline-edit.ts", "  if (!resolved.length) return false;\n  store.beginHistoryGroup(",
     ('  if (operation === "delete") resolved = kemPhuDe(resolved);\n'
      "  if (!resolved.length) return false;\n  store.beginHistoryGroup(")),
    ("apps/web/src/hooks/useKeyboardShortcuts.ts", 'import { openMediaImport } from "../services/open-media-import";\n',
     'import { openMediaImport } from "../services/open-media-import";\nimport { kemPhuDe } from "../xuong/phu_de";\n'),
    ("apps/web/src/hooks/useKeyboardShortcuts.ts",
     "    const deleteSelection = async (cut: boolean) => {\n      const ids = editableIds();\n",
     "    const deleteSelection = async (cut: boolean) => {\n      const ids = kemPhuDe(editableIds());\n"),
    ("apps/web/src/stores/project/clip-slice.ts", 'import { saveMediaBlob, deleteMediaBlob } from "../../services/media-storage";\n',
     ('import { saveMediaBlob, deleteMediaBlob } from "../../services/media-storage";\n'
      'import { kemPhuDe } from "../../xuong/phu_de";\n')),
    ("apps/web/src/stores/project/clip-slice.ts", "planRippleDelete(state.getFullProject(), clipIds, uuidv4()),",
     "planRippleDelete(state.getFullProject(), clipIds, uuidv4(), new Set(kemPhuDe(clipIds))),"),
    ("packages/core/src/editing/ripple-delete.ts",
     ('  _operationId: string,\n): TimelineToolPlan {\n'
      '  return diffPlan(project, rippleDeleteWork(project, clipIds), "Ripple delete");\n'),
     ('  _operationId: string,\n  textClipIds: ReadonlySet<string> = new Set(),\n): TimelineToolPlan {\n'
      "  const textClips = project.textClips?.filter((clip) => !textClipIds.has(clip.id));\n"
      '  return diffPlan(project, rippleDeleteWork({ ...project, textClips }, clipIds), "Ripple delete");\n')),
    # Mở từ Xưởng thì không hỏi khôi phục dự án khác: bản sửa đã nằm trong kho.
    ("apps/web/src/hooks/useProjectRecovery.ts",
     "        const saves = await autoSaveManager.checkForRecovery();\n",
     ('        const saves = new URLSearchParams(window.location.search).has("xuong")\n'
     "          ? []\n          : await autoSaveManager.checkForRecovery();\n")),
]  # fmt: skip


def chay(cmd: list[str], cwd: Path) -> None:
    print(">", " ".join(cmd), flush=True)
    exe = shutil.which(cmd[0])
    if exe is None:
        raise SystemExit(f"Máy chưa có {cmd[0]}. Xem phần Cài đặt trong README.")
    subprocess.run([exe, *cmd[1:]], cwd=cwd, check=True)


def lay_nguon() -> None:
    if not (NGUON / ".git").exists():
        NGUON.mkdir(exist_ok=True)
        chay(["git", "init", "-q"], NGUON)
        chay(["git", "remote", "add", "origin", REPO], NGUON)
    dau = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=NGUON, capture_output=True, text=True, check=False
    ).stdout.strip()
    if dau != COMMIT:
        chay(["git", "fetch", "-q", "--depth", "1", "origin", COMMIT], NGUON)
        chay(["git", "checkout", "-q", "-f", COMMIT], NGUON)


def va() -> None:
    chay(["git", "checkout", "-q", "--", *sorted({f for f, _, _ in VA})], NGUON)
    for file, cu, moi in VA:
        path = NGUON / file
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if text.count(cu) != 1:
            raise SystemExit(f"Không vá được {file}: đoạn gốc đã đổi. Kiểm tra lại COMMIT.")
        path.write_text(text.replace(cu, moi), encoding="utf-8", newline="\n")
    shutil.copytree(GOC / "editor" / "xuong", NGUON / "apps" / "web" / "src" / "xuong", dirs_exist_ok=True)
    print("Đã gắn cầu nối.")


def build() -> None:
    os.environ.setdefault("CI", "1")
    if not (NGUON / "apps" / "web" / "node_modules").exists():
        chay([*PNPM, "install", "--frozen-lockfile", "--filter", "@openreel/web..."], NGUON)
    if not (NGUON / "packages/core/src/wasm/fft/build/fft.wasm").exists():
        chay([*PNPM, "build:wasm"], NGUON)
    chay(["npx", "vite", "build"], NGUON / "apps" / "web")
    moi = DICH.with_name("editor_dist.moi")
    shutil.rmtree(moi, ignore_errors=True)
    shutil.copytree(NGUON / "apps" / "web" / "dist", moi)
    shutil.copyfile(NGUON / "LICENSE", moi / "OPENREEL_LICENSE.txt")
    shutil.rmtree(DICH, ignore_errors=True)
    moi.rename(DICH)
    print("Đã build trình sửa vào", DICH)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    p = argparse.ArgumentParser()
    p.add_argument("--chi-va", action="store_true")
    a = p.parse_args()
    lay_nguon()
    va()
    if not a.chi_va:
        build()

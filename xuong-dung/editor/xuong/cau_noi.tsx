// Cầu nối giữa OpenReel và Xưởng Dựng: mở dự án từ kho, tự lưu về kho, bản xuất gửi thẳng về kho.
import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { compareRegisteredFont, createCustomFontReader, registerEmbeddedFont } from "../components/editor/inspector/font-options";
import { registerPackagedFonts } from "../services/font-embedding";
import { loadEngineModules } from "../services/lazy-engines";
import { createProjectPackage, readProjectPackageContents } from "../services/project-package";
import { useProjectStore } from "../stores/project-store";
import { useTimelineStore } from "../stores/timeline-store";
import { useUIStore } from "../stores/ui-store";
import { maXuong } from "./truoc";

const API = `/api/du-an/${encodeURIComponent(maXuong ?? "")}`;
const CHO_LUU_MS = 8000;

async function doc(r: Response) {
  if (r.ok) return r;
  const d = (await r.json().catch(() => null)) as { detail?: string } | null;
  throw new Error(d?.detail ?? `Máy chủ báo lỗi ${r.status}`);
}

async function moDuAn(banGoc: boolean): Promise<void> {
  const goi = await (await doc(await fetch(`${API}/oreel${banGoc ? "?goc=true" : ""}`))).blob();
  const noiDung = await readProjectPackageContents(goi);
  await loadEngineModules();
  await registerPackagedFonts(noiDung.fonts, {
    compare: compareRegisteredFont,
    register: (family, data, o) => registerEmbeddedFont(family, data, { readOnly: o.readOnly }),
  });
  const timeline = useTimelineStore.getState();
  timeline.stop();
  timeline.seekToStart();
  useUIStore.getState().clearSelection();
  useProjectStore.getState().loadProject(noiDung.project);
  useTimelineStore.getState().zoomToFit(noiDung.project.timeline.duration || 5);
}

// Chỉ tính là đã sửa khi nội dung đổi thật. Lúc vừa mở, trình sửa còn tự nạp sóng âm, ảnh nhỏ và đổi đối tượng dự án.
const BO_QUA = new Set(["modifiedAt", "thumbnailUrl", "waveformData", "filmstripThumbnails", "blob", "fileHandle",
  "isPlaceholder"]);
const dauVan = () =>
  JSON.stringify(useProjectStore.getState().getFullProject(), (k, v: unknown) => (BO_QUA.has(k) ? undefined : v));

async function luuVeKho(): Promise<void> {
  const font = await createCustomFontReader();
  const goi = await createProjectPackage(useProjectStore.getState().getFullProject(), {
    resolveFont: font.read,
    isUserFont: font.isUserFont,
  });
  await doc(await fetch(`${API}/oreel`, { method: "PUT", body: goi }));
}

const cuoi = (c: { startTime: number; duration: number }) => c.startTime + c.duration;

/** Các khối chỉ có tiếng kéo dài quá khung hình cuối: xuất ra sẽ thành đuôi màn hình đen. */
function tiengThua() {
  const { timeline, mediaLibrary } = useProjectStore.getState().project;
  const loai = new Map(mediaLibrary.items.map((m) => [m.id, m.type]));
  const clips = timeline.tracks.flatMap((t) => t.clips);
  const hetHinh = Math.max(0, ...clips.filter((c) => loai.get(c.mediaId) !== "audio").map(cuoi));
  const thua = hetHinh ? clips.filter((c) => loai.get(c.mediaId) === "audio" && cuoi(c) > hetHinh + 0.05) : [];
  return { hetHinh, thua };
}

async function catTiengTheoHinh(): Promise<void> {
  const { hetHinh, thua } = tiengThua();
  const store = useProjectStore.getState();
  store.beginHistoryGroup("Cắt nhạc theo hình");
  try {
    for (const c of thua) {
      const kq = c.startTime >= hetHinh - 0.05
        ? await store.removeClip(c.id)
        : await store.trimClip(c.id, undefined, c.inPoint + (hetHinh - c.startTime) * (c.speed ?? 1));
      if (!kq.success) throw new Error(kq.error?.message ?? "Trình sửa không cắt được khối này.");
    }
  } finally {
    store.endHistoryGroup();
  }
}

type TinhTrang = { chu: string; loi?: boolean; ban?: boolean };

function Thanh() {
  const [tt, datTT] = useState<TinhTrang>({ chu: "Đang mở dự án…", ban: true });
  const [daXuat, datDaXuat] = useState(false);
  const nhacDai = useProjectStore(() => tiengThua().thua.length > 0);
  const sanSang = useRef(false);
  const dangLuu = useRef(false);
  const banDaLuu = useRef("");
  const maMo = useRef("");

  const mo = useCallback(async (banGoc: boolean) => {
    sanSang.current = false;
    datTT({ chu: "Đang mở dự án…", ban: true });
    try {
      await moDuAn(banGoc);
      maMo.current = useProjectStore.getState().project.id;
      banDaLuu.current = dauVan();
      sanSang.current = true;
      datTT({ chu: "Đã mở" });
    } catch (e) {
      datTT({ chu: `Không mở được: ${(e as Error).message}`, loi: true });
    }
  }, []);

  // Người dùng có thể mở dự án khác ngay trong trình sửa. Dự án đó không được lưu đè lên dự án của Xưởng.
  const dungDuAn = useCallback(() => sanSang.current && useProjectStore.getState().project.id === maMo.current, []);

  const luu = useCallback(async () => {
    if (!sanSang.current || dangLuu.current || useUIStore.getState().exportState.isExporting) return;
    if (!dungDuAn()) {
      datTT({ chu: "Đang mở dự án khác, không lưu vào Xưởng", loi: true });
      return;
    }
    const ban = dauVan();
    dangLuu.current = true;
    datTT({ chu: "Đang lưu…", ban: true });
    try {
      await luuVeKho();
      banDaLuu.current = ban;
      datTT({ chu: `Đã lưu ${new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}` });
    } catch (e) {
      datTT({ chu: `Chưa lưu được: ${(e as Error).message}`, loi: true });
    } finally {
      dangLuu.current = false;
    }
  }, [dungDuAn]);

  useEffect(() => {
    void mo(false);
    let hen: ReturnType<typeof setTimeout> | undefined;
    const bo = useProjectStore.subscribe((s, truoc) => {
      if (!sanSang.current || s.project === truoc.project) return;
      clearTimeout(hen);
      hen = setTimeout(() => {
        if (dauVan() !== banDaLuu.current) void luu();
      }, CHO_LUU_MS);
    });
    const roi = (e: BeforeUnloadEvent) => {
      if (dungDuAn() && dauVan() !== banDaLuu.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", roi);
    // Bản xuất MP4/MOV của trình sửa đi thẳng về kho thay vì tải xuống.
    (window as unknown as { __xuongXuat?: unknown }).__xuongXuat = (tep: Blob, ten: string, xong?: () => void) => {
      if (!/\.(mp4|mov)$/i.test(ten) || !dungDuAn()) return false;
      datTT({ chu: "Đang gửi bản xuất về Xưởng…", ban: true });
      void fetch(`${API}/xuat`, { method: "PUT", body: tep })
        .then(doc)
        .then(async () => {
          datDaXuat(true);
          await luu();
          datTT({ chu: "Bản xuất đã về Xưởng" });
        })
        .catch((e: Error) => datTT({ chu: `Chưa gửi được bản xuất: ${e.message}`, loi: true }))
        .finally(() => xong?.());
      return true;
    };
    return () => {
      clearTimeout(hen);
      bo();
      window.removeEventListener("beforeunload", roi);
    };
  }, [mo, luu, dungDuAn]);

  const ve = async () => {
    if (dungDuAn() && dauVan() !== banDaLuu.current) await luu();
    window.location.href = `/xuong/#${maXuong}`;
  };

  return (
    <div className="xuong-thanh" role="region" aria-label="Xưởng Dựng">
      <button type="button" onClick={() => void ve()} className={daXuat ? "chinh" : ""}>
        {daXuat ? "Về Xưởng để đăng" : "← Về Xưởng"}
      </button>
      <span role="status" className={tt.loi ? "loi" : ""}>{tt.chu}</span>
      {nhacDai && (
        <button
          type="button"
          className="chinh"
          title="Nhạc đang dài hơn hình, phần thừa sẽ thành màn hình đen khi xuất"
          onClick={() => {
            catTiengTheoHinh().catch((e: Error) => datTT({ chu: `Chưa cắt được nhạc: ${e.message}`, loi: true }));
          }}
        >
          Cắt nhạc theo hình
        </button>
      )}
      <button type="button" disabled={tt.ban} onClick={() => void luu()}>Lưu</button>
      <button
        type="button"
        disabled={tt.ban}
        title="Bỏ các chỉnh sửa và mở lại đúng bản tách lớp từ Colab"
        onClick={() => {
          if (window.confirm("Mở lại bản gốc từ Colab? Các chỉnh sửa hiện tại sẽ bị thay khi bạn sửa tiếp.")) void mo(true);
        }}
      >
        Bản gốc
      </button>
    </div>
  );
}

const CSS = `
.xuong-thanh{position:fixed;z-index:2147483000;left:12px;bottom:12px;display:flex;align-items:center;gap:8px;
 padding:5px 6px;border-radius:9px;background:#18150f;color:#f4efe6;border:1px solid #4a4030;font:500 12px/1.2 system-ui,sans-serif;
 box-shadow:0 6px 20px rgba(0,0,0,.45)}
.xuong-thanh span{max-width:300px;padding:0 4px;color:#c9bfae}
.xuong-thanh span.loi{color:#ff9d8a}
.xuong-thanh button{padding:6px 10px;border-radius:6px;background:#2b2519;color:inherit;border:0;cursor:pointer;font:inherit}
.xuong-thanh button:hover{background:#3a3222}
.xuong-thanh button:disabled{opacity:.5;cursor:default}
.xuong-thanh button.chinh{background:#f2a93b;color:#1b1407}
.xuong-thanh button:focus-visible{outline:2px solid #f2a93b;outline-offset:2px}
`;

if (maXuong) {
  const kieu = document.createElement("style");
  kieu.textContent = CSS;
  document.head.append(kieu);
  const cho = document.createElement("div");
  document.body.append(cho);
  createRoot(cho).render(<Thanh />);
}

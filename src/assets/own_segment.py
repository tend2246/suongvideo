"""Tách clip quay thô (một mạch, không có điểm cắt) thành các đoạn dùng được.

Bước 1, chuyển động máy: dựng lại Apostolidis, Apostolidis, Mezaris (MMM 2018), Thuật toán 1. Luồng quang học ở bốn góc
khung cho ba trục (ngang, dọc, gần/xa); lọc thông thấp 1 Hz; đoạn giữa hai lần đổi chiều mà dịch chuyển đủ lớn là một
thao tác máy. Ngưỡng nằm ở `own_source.segment` trong configs/production.yaml.
Bước 2, phần thêm cho video sản phẩm (không có trong bài): đoạn quá dài được cắt ở lúc vật và tay ít động nhất, không
chia đều; đo rung, mờ, sáng để người duyệt biết đoạn nào kém.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy.signal import butter, sosfiltfilt

Array = Any  # mảng numpy; numpy là extra `footage` nên kiểm kiểu phải chạy được cả khi chưa cài

WIDTH = 320
SAMPLE_HZ = 10.0  # bước 10% fps = 10 mẫu mỗi giây


@dataclass(frozen=True)
class Config:
    cutoff_hz: float
    min_displacement: float
    min_sec: float
    hard_cut: float
    target_min_sec: float
    target_max_sec: float
    still_below: float
    same_look: float
    edge_sec: float

    @classmethod
    def load(cls, cfg: dict[str, Any]) -> Config:
        own, clips = cfg["own_source"], cfg["clips"]
        return cls(
            **own["segment"],
            **own["empty"],
            target_min_sec=float(clips["target_min_sec"]),
            target_max_sec=float(clips["target_max_sec"]),
        )


@dataclass
class Signals:
    hz: float
    duration: float
    width: int
    height: int
    v: Array  # (n, 3): ngang, dọc, gần/xa; 1.0 = dịch 5% khung giữa hai mẫu
    action: Array  # chuyển động còn lại sau khi trừ chuyển động máy: tay, sản phẩm
    sharp: Array
    bright: Array
    colour_jump: Array
    hist: Array  # phân bố màu từng mẫu, để biết hai đoạn liền nhau có cùng cảnh không


@dataclass
class Segment:
    start: float
    end: float
    camera: str
    metrics: dict[str, float] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"duration": round(self.duration, 3)}


def _quarter_flow(prev: Array, cur: Array) -> tuple[Array, float]:
    """Vector dịch trung bình của bốn góc (trên-trái, trên-phải, dưới-trái, dưới-phải) và chuyển động riêng của vật."""
    h, w = prev.shape
    means = np.zeros((4, 2))
    starts: list[Array] = []
    moves: list[Array] = []
    for q, (y, x) in enumerate([(0, 0), (0, w // 2), (h // 2, 0), (h // 2, w // 2)]):
        pts = cv2.goodFeaturesToTrack(prev[y : y + h // 2, x : x + w // 2], 60, 0.01, 5)
        if pts is None:
            continue
        pts = pts + np.array([[[x, y]]], dtype=np.float32)
        nxt, ok, _ = cv2.calcOpticalFlowPyrLK(prev, cur, pts, None, winSize=(21, 21), maxLevel=3)
        good = ok.ravel() == 1
        if not good.any():
            continue
        flow = (nxt - pts).reshape(-1, 2)[good]
        means[q] = flow.mean(axis=0)
        starts.append(pts.reshape(-1, 2)[good])
        moves.append(flow)
    if not moves:
        return means, 0.0
    p, f = np.concatenate(starts), np.concatenate(moves)
    model = None
    if len(p) >= 6:
        model, _ = cv2.estimateAffinePartial2D(p, p + f, method=cv2.RANSAC, ransacReprojThreshold=1.5)
    camera = p @ model[:, :2].T + model[:, 2] - p if model is not None else np.median(f, axis=0)
    return means, float(np.linalg.norm(f - camera, axis=1).mean()) / w


def read_signals(video: Path) -> Signals:
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    v: list[list[float]] = []
    action: list[float] = []
    sharp: list[float] = []
    bright: list[float] = []
    jump: list[float] = []
    hists: list[Array] = []
    prev: Any = None
    prev_hist: Any = None
    # lấy mẫu theo thời gian thật của khung hình: điện thoại hay quay với tốc độ khung thay đổi
    n, last, size = 0, 0.0, (0, 0)
    while cap.grab():
        last = max(last, cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
        if last >= n / SAMPLE_HZ - 1e-3:
            ok, frame = cap.retrieve()
            if not ok:
                break
            size = (frame.shape[1], frame.shape[0])
            small = cv2.resize(frame, (WIDTH, round(WIDTH * size[1] / size[0])), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 4, 4], [0, 180, 0, 256, 0, 256])
            hist = cv2.normalize(hist, None, 1.0, 0.0, cv2.NORM_L1)
            if prev is None:
                v.append([0.0, 0.0, 0.0])
                action.append(0.0)
                jump.append(0.0)
            else:
                m, rest = _quarter_flow(prev, gray)
                h, w = gray.shape
                mx, my = m.mean(axis=0)
                flipped = m * np.array([[-1.0], [1.0], [-1.0], [1.0]])  # đảo hai góc trái: phóng to thì tổng dương
                v.append([mx / (0.05 * w), my / (0.05 * h), flipped[:, 0].mean() / (0.05 * float(np.hypot(w, h)))])
                action.append(rest)
                jump.append(float(np.abs(hist - prev_hist).sum()) / 2.0)
            k = 512 / max(size)  # cạnh dài 512 như variance_of_laplacian của dự án, để dùng chung ngưỡng
            fine = cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else frame
            sharp.append(float(cv2.Laplacian(cv2.cvtColor(fine, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()))
            bright.append(float(gray.mean()))
            hists.append(hist.ravel())
            prev, prev_hist = gray, hist
            n += 1
    cap.release()
    if n == 0:
        raise ValueError(f"không đọc được hình trong {video}")
    return Signals(
        SAMPLE_HZ, last + 1 / fps, size[0], size[1], np.array(v), np.array(action), np.array(sharp), np.array(bright),
        np.array(jump), np.array(hists),
    )  # fmt: skip


def smooth(x: Array, hz: float, cutoff: float) -> Array:
    if len(x) < 16 or cutoff >= hz / 2:
        return x
    out: Array = sosfiltfilt(butter(4, cutoff, fs=hz, output="sos"), x)
    return out


def _moves(x: Array, least: float) -> list[tuple[int, int, int]]:
    """Các đoạn cùng một chiều có tổng dịch chuyển vượt ngưỡng: (đầu, cuối, chiều)."""
    sign = np.sign(x)
    edges = [0, *(np.flatnonzero(sign[1:] != sign[:-1]) + 1).tolist(), len(x)]
    return [(a, b, int(np.sign(x[a:b].sum()))) for a, b in pairwise(edges) if np.abs(x[a:b]).sum() > least]


# điểm ảnh dịch sang phải nghĩa là máy lia sang trái
NAMES = {
    (0, 1): "lia trái", (0, -1): "lia phải", (1, 1): "ngửa lên",
    (1, -1): "chúc xuống", (2, 1): "lại gần", (2, -1): "ra xa",
}  # fmt: skip


def camera_parts(sig: Signals, cfg: Config) -> list[tuple[int, int, str]]:
    """Chia cả video theo thao tác máy; phần còn lại là "tĩnh". Đơn vị là chỉ số mẫu."""
    n = len(sig.v)
    low = [smooth(sig.v[:, k], sig.hz, cfg.cutoff_hz) for k in range(3)]
    found = [(a, b, NAMES[(k, d)]) for k in (0, 1) for a, b, d in _moves(low[k], cfg.min_displacement)]
    for a, b, d in _moves(low[2], cfg.min_displacement):
        if all(b <= s or a >= e for s, e, _ in found):
            found.append((a, b, NAMES[(2, d)]))
    cuts = {0, n, *(x for a, b, _ in found for x in (a, b))}
    cuts |= {int(i) for i in np.flatnonzero(sig.colour_jump > cfg.hard_cut)}
    parts = []
    for a, b in pairwise(sorted(cuts)):
        names = [name for s, e, name in found if s <= a and b <= e]
        parts.append((a, b, " + ".join(names) or "tĩnh"))
    return _drop_short(parts, cfg.min_sec * sig.hz)


def _drop_short(parts: list[tuple[int, int, str]], least: float) -> list[tuple[int, int, str]]:
    """Đoạn ngắn hơn `min_sec` chia đôi cho hai đoạn bên cạnh, như bài gốc."""
    parts = list(parts)
    while len(parts) > 1:
        i = min(range(len(parts)), key=lambda k: parts[k][1] - parts[k][0])
        a, b, _ = parts[i]
        if b - a >= least:
            break
        mid = a if i == len(parts) - 1 else b if i == 0 else (a + b) // 2
        if i > 0:
            parts[i - 1] = (parts[i - 1][0], b if i == len(parts) - 1 else mid, parts[i - 1][2])
        if i < len(parts) - 1:
            parts[i + 1] = (a if i == 0 else mid, parts[i + 1][1], parts[i + 1][2])
        del parts[i]
    return parts


def merge_short(parts: list[tuple[int, int, str]], sig: Signals, cfg: Config) -> list[tuple[int, int, str]]:
    """Đoạn ngắn hơn `target_min_sec` không đủ cho một câu thoại: gộp vào đoạn bên cạnh giống màu hơn. Không gộp qua
    điểm cắt sẵn trong file và không vượt `target_max_sec`; không gộp được thì giữ nguyên."""
    parts = list(parts)
    lo, hi = cfg.target_min_sec * sig.hz, cfg.target_max_sec * sig.hz
    stuck: set[tuple[int, int]] = set()

    def gap(i: int, j: int) -> float:
        (a, b, _), (c, d, _) = parts[i], parts[j]
        return float(np.abs(sig.hist[a:b].mean(axis=0) - sig.hist[c:d].mean(axis=0)).sum()) / 2.0

    while True:
        short = [i for i, (a, b, _) in enumerate(parts) if b - a < lo and (a, b) not in stuck]
        if not short:
            return parts
        i = min(short, key=lambda k: parts[k][1] - parts[k][0])
        options = [
            j for j in (i - 1, i + 1)
            if 0 <= j < len(parts)
            and parts[j][1] - parts[j][0] + parts[i][1] - parts[i][0] <= hi
            and sig.colour_jump[parts[max(i, j)][0]] <= cfg.hard_cut
        ]  # fmt: skip
        if not options:
            stuck.add(parts[i][:2])
            continue
        j = min(options, key=lambda k: gap(i, k))
        first, last = min(i, j), max(i, j)
        longer = max((i, j), key=lambda k: parts[k][1] - parts[k][0])
        parts[first : last + 1] = [(parts[first][0], parts[last][1], parts[longer][2])]


def split_long(a: int, b: int, action: Array, hz: float, cfg: Config) -> list[tuple[int, int]]:
    """Cắt đoạn dài hơn `target_max_sec` tại những lúc ít động nhất (quy hoạch động), mỗi phần trong khoảng cho phép."""
    lo, hi = max(1, round(cfg.target_min_sec * hz)), round(cfg.target_max_sec * hz)
    if b - a <= hi:
        return [(a, b)]
    kernel = np.ones(3) / 3
    cost = np.convolve(action[a:b], kernel, mode="same")
    cost = cost / (np.median(cost) + 1e-9)
    n = b - a
    best = np.full(n + 1, np.inf)
    back = np.zeros(n + 1, dtype=int)
    best[0] = 0.0
    for j in range(lo, n + 1):
        for i in range(max(0, j - hi), j - lo + 1):
            c = best[i] + (cost[j] if j < n else 0.0) + 0.25  # 0.25: không cắt vụn khi không cần
            if c < best[j]:
                best[j], back[j] = c, i
    if not np.isfinite(best[n]):
        return [(a, b)]
    out, j = [], n
    while j > 0:
        out.append((a + int(back[j]), a + j))
        j = int(back[j])
    return out[::-1]


def empty_mask(sig: Signals, is_empty: Callable[[float], bool], cfg: Config) -> Array:
    """Đánh dấu khúc chỉ có nền. `is_empty(giây)` gọi model nên chỉ hỏi một lần cho mỗi lúc hình đứng yên,
    rồi lan sang mọi khung có màu giống hệt khung trống đó."""
    n = len(sig.action)
    mask = np.zeros(n, dtype=bool)
    still = sig.action < cfg.still_below
    i = 0
    while i < n:
        j = i
        while j < n and still[j]:
            j += 1
        if j - i >= 0.4 * sig.hz and not mask[(i + j) // 2]:
            mid = (i + j) // 2
            if is_empty(mid / sig.hz):
                mask |= np.abs(sig.hist - sig.hist[mid]).sum(axis=1) / 2.0 < cfg.same_look
        i = j + 1
    pad = round(cfg.edge_sec * sig.hz)
    return np.convolve(mask, np.ones(2 * pad + 1), mode="same") > 0


def segment_shown(sig: Signals, empty: Array, cfg: Config) -> list[Segment]:
    """Như `segment` nhưng bỏ hẳn các khúc trống."""
    if not empty.any():
        return segment(sig, cfg)
    out: list[Segment] = []
    edges = [0, *(np.flatnonzero(empty[1:] != empty[:-1]) + 1).tolist(), len(empty)]
    for a, b in pairwise(edges):
        if empty[a] or b - a < cfg.min_sec * sig.hz:
            continue
        part = replace(sig, duration=(b - a) / sig.hz, **{
            k: getattr(sig, k)[a:b] for k in ("v", "action", "sharp", "bright", "colour_jump", "hist")
        })  # fmt: skip
        for s in segment(part, cfg):
            s.start, s.end = round(s.start + a / sig.hz, 3), round(min(s.end + a / sig.hz, sig.duration), 3)
            out.append(s)
    return out


def segment(sig: Signals, cfg: Config) -> list[Segment]:
    low = np.stack([smooth(sig.v[:, k], sig.hz, cfg.cutoff_hz) for k in range(3)], axis=1)
    jitter = np.linalg.norm(sig.v[:, :2] - low[:, :2], axis=1)
    speed = np.linalg.norm(low[:, :2], axis=1)
    out = []
    for a, b, camera in merge_short(camera_parts(sig, cfg), sig, cfg):
        for s, e in split_long(a, b, sig.action, sig.hz, cfg):
            m = {
                "sharp": float(np.median(sig.sharp[s:e])),
                "bright": float(sig.bright[s:e].mean()),
                "shake": float(np.sqrt((jitter[s:e] ** 2).mean())),
                "speed": float(speed[s:e].mean()),
                "action": float(sig.action[s:e].mean()),
            }
            end = sig.duration if e == len(sig.v) else e / sig.hz
            out.append(Segment(round(s / sig.hz, 3), round(end, 3), camera, {k: round(x, 5) for k, x in m.items()}))
    return out

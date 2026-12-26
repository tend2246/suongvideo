"""Sinh mưa, tia sét và tiếng giông cục bộ cho timeline dọc của Xưởng."""

import math
import subprocess
from itertools import pairwise
from pathlib import Path

import cv2 as cv
import numpy as np
from scipy import signal
from scipy.io.wavfile import write

W, H = 720, 1280


def strikes(duration: float, starts: list[float]) -> list[float]:
    # Tránh các điểm chuyển cảnh, không chớp dồn khi nhiều cảnh ngắn.
    times = []
    for start in sorted(starts):
        moment = round((start + 0.45) * 30) / 30
        if 0 <= moment <= duration - 1 and (not times or moment - times[-1] >= 2.5):
            times.append(moment)
    return times


def bolt(rng, x, y, dx, dy):
    canvas = np.zeros((H, W), np.uint8)

    def line(a, b, width, power, depth):
        pts = [a, b]
        for j in range(depth):
            n = [a]
            for u, v in pairwise(pts):
                d = v - u
                n.extend([(u + v) * 0.5 + np.array([-d[1], d[0]]) * rng.uniform(-0.23, 0.23), v])
            pts = n
        cv.polylines(canvas, [np.int32(pts)], False, power, width, cv.LINE_AA)
        if depth > 5:
            for k in range(10):
                u = pts[rng.integers(3, int(len(pts) * 0.81))]
                line(
                    u,
                    u + np.array([rng.choice([-1, 1]) * rng.uniform(50, 210), rng.uniform(90, 295)]),
                    1,
                    int(rng.uniform(95, 210)),
                    5,
                )

    a = np.array([x, y])
    line(a, a + [dx, dy], 3, 255, 8)
    core = canvas.astype(np.float32)
    glow = cv.GaussianBlur(core, (0, 0), 4) * 2.8
    wide = cv.resize(cv.GaussianBlur(cv.resize(core, (180, 320), interpolation=cv.INTER_AREA), (0, 0), 8), (W, H)) * 11
    return np.clip(
        cv.merge([core + glow * 1.7 + wide * 1.5, core + glow * 0.92 + wide * 0.5, core + glow * 0.74 + wide * 0.32]),
        0,
        255,
    ).astype("uint8")


def rain_video(folder: Path, duration: float, times: list[float], rng):
    bolts = [
        bolt(rng, *a)
        for a in [
            (255, -15, -185, 900),
            (458, -20, 198, 920),
            (90, -20, 184, 815),
            (670, -15, -210, 990),
            (495, -12, 167, 780),
        ]
    ]
    rain = []
    for n, s, length, v in [(660, 23, 19, 48), (280, 42, 37, 90), (61, 69, 73, 125)]:
        rain.append(
            (
                rng.uniform(0, W + 110, n),
                rng.uniform(0, H + 110, n),
                rng.uniform(0.78, 1.25, n) * s,
                length,
                rng.uniform(0.4, 1, n) * v,
            )
        )

    cmd = "ffmpeg -v error -y -f rawvideo -pix_fmt bgr24 -s 720x1280 -r 30 -i - -an -c:v libx264 -preset veryfast -crf 14 -pix_fmt yuv420p rain.mp4"
    with subprocess.Popen(cmd.split(), cwd=folder, stdin=subprocess.PIPE) as enc:
        assert enc.stdin
        for i in range(math.ceil(duration * 30)):
            t = i / 30
            wind = 0.24 + 0.10 * math.sin(t * 1.8) + 0.04 * math.cos(t * 4)
            frame = np.zeros((H, W), np.uint8)
            for j, (x, y, s, length, v) in enumerate(rain):
                x[:] = (x - s * wind) % (W + 110)
                y[:] = (y + s) % (H + 110)
                for u, w, c in zip(x.astype(int) - 30, y.astype(int) - 100, v):
                    cv.line(frame, (u, w), (u - int(wind * length), w + length), int(c), 1 if j < 2 else 2, cv.LINE_AA)
            frame = cv.GaussianBlur(frame, (3, 3), 0.6)
            img = cv.merge([frame, cv.convertScaleAbs(frame, alpha=0.90), cv.convertScaleAbs(frame, alpha=0.76)])
            for index, moment in enumerate(times):
                k = i - round(moment * 30)
                if 0 <= k < 15:
                    power = [0.72, 1, 1, 0.93, 0.76, 0.65, 0.55, 0.5, 0.42, 0.36, 0.25, 0.2, 0.14, 0.09, 0.05][k]
                    img = cv.addWeighted(img, 1, bolts[index % len(bolts)], power, 0)
                    img = cv.add(img, (int(63 * power**3), int(45 * power**3), int(33 * power**3), 0))
            enc.stdin.write(img.tobytes())

    if enc.returncode:
        raise RuntimeError("FFmpeg không tạo được lớp mưa.")


def thunder_audio(folder: Path, duration: float, times: list[float], rng):
    sr = 48000
    N = round(sr * duration)
    t = np.arange(N) / sr

    def noise(f1, f2, size=N):
        x = signal.sosfilt(signal.butter(3, [f1, f2], fs=sr, output="sos", btype="bandpass"), rng.normal(size=size))
        return x / x.std()

    bed = []
    for channel in range(2):
        r = (noise(320, 3200) * 0.006 + noise(2400, 9100) * 0.0055 + noise(100, 480) * 0.004) * (
            1 + 0.19 * np.sin(2 * t)
        )
        for _ in range(round(97 * duration)):
            i = rng.integers(N - 2400)
            u = t[:2400]
            f = rng.uniform(520, 3400)
            r[i : i + 2400] += rng.uniform(0.006, 0.036) * np.exp(-u * 138) * np.sin(6.283 * f * u * (1 + u * 3))
        bed.append(r)
    storm = np.zeros(N)
    for m in times:
        window = slice(round(m * sr), round((m + 4) * sr))
        u = t[window] - m - 0.14
        v = np.maximum(u, 0)

        def env(a, b, v=v):
            return (1 - np.exp(-a * v)) * np.exp(-b * v)

        storm[window] += (
            noise(40, 119, len(u)) * 0.052 * env(38, 1.5) * (1 + 0.24 * np.sin(16 * u))
            + noise(80, 480, len(u)) * 0.028 * env(140, 4)
            + noise(430, 3800, len(u)) * 0.021 * env(360, 12)
        )
        for delay in [0.09, 0.23, 0.52, 0.89, 1.45]:
            w = np.maximum(0, u - delay)
            storm[window] += noise(49, 202, len(u)) * 0.025 * np.exp(-delay) * np.exp(-w * 4) * (1 - np.exp(-w * 66))
    fade = np.clip((duration - t) * 2.5, 0, 1) * np.clip(t * 14, 0, 1)
    write(
        folder / "storm.wav",
        sr,
        np.int16(np.clip(np.array([bed[0] + storm, bed[1] + np.roll(storm, 64)]).T * fade[:, None], -0.9, 0.9) * 32767),
    )


def generate(folder: Path, duration: float, starts: list[float]):
    if not math.isfinite(duration) or duration < 0.1:
        raise ValueError("Thời lượng không hợp lệ để tạo mưa.")
    rng = np.random.default_rng(2601)
    times = strikes(duration, starts)
    rain_video(folder, duration, times, rng)
    thunder_audio(folder, duration, times, rng)

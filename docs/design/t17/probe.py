"""Offline FFmpeg timing experiment for T17. No project imports or external assets."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def run(*args: str) -> str:
    proc = subprocess.run(
        args, check=False, capture_output=True, text=True, timeout=120
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1500:])
    return proc.stdout


def probe(folder: Path, mode: str) -> tuple[int, float, float]:
    out = folder / f"{mode}.mp4"
    pad = ",tpad=stop_mode=clone:stop=6" if mode == "padded" else ""
    join = (
        "concat=n=2:v=1:a=0"
        if mode == "cut"
        else ("xfade=transition=fade:duration=0.2:offset=" + ("3" if pad else "2.8"))
    )
    graph = (
        f"[0:v]settb=1/30,setpts=N{pad}[a];[1:v]settb=1/30,setpts=N[b];"
        f"[a][b]{join}[joined];"
        "[joined]eq=saturation=1.08:enable='gte(n,15)*lt(n,36)'[base];"
        "[3:v]setpts=PTS-STARTPTS+1/TB[badge];"
        "[base][badge]overlay=x=24:y=54:repeatlast=0:eof_action=pass:shortest=0:"
        "enable='gte(t,1)*lt(t,1.5)',format=yuv420p[vout]"
    )
    run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=360x640:r=30:d=3",
        "-f",
        "lavfi",
        "-i",
        "smptebars=s=360x640:r=30:d=3",
        "-f",
        "lavfi",
        "-i",
        "sine=f=440:r=48000:d=6",
        "-f",
        "lavfi",
        "-i",
        "color=c=cyan@0.5:s=72x24:r=30:d=0.5,format=rgba",
        "-filter_complex",
        graph,
        "-map",
        "[vout]",
        "-map",
        "2:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        str(out),
    )
    return measure(out)


def chain_probe(folder: Path) -> tuple[int, float, float]:
    """Eleven one-second clips with ten joins, all five catalog transitions."""
    out = folder / "chain.mp4"
    transitions = ("wipeleft", "slideup", "circleopen", "radial", "hblur") * 2
    parts = ["[0:v]split=11" + "".join(f"[s{i}]" for i in range(11))]
    for i in range(11):
        parts.append(
            f"[s{i}]trim=start_frame={i * 30}:end_frame={(i + 1) * 30},settb=1/30,setpts=N[v{i}]"
        )
    previous = "v0"
    for i, name in enumerate(transitions, 1):
        parts.append(f"[{previous}]tpad=stop_mode=clone:stop=6[p{i}]")
        parts.append(
            f"[p{i}][v{i}]xfade=transition={name}:duration=0.2:offset={i},"
            f"settb=1/30,setpts=N[j{i}]"
        )
        previous = f"j{i}"
    run(
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=180x320:r=30:d=11",
        "-f",
        "lavfi",
        "-i",
        "sine=f=440:r=48000:d=11",
        "-filter_complex",
        ";".join(parts),
        "-map",
        "[j10]",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(out),
    )
    return measure(out)


def measure(out: Path) -> tuple[int, float, float]:
    streams = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-show_streams",
            "-of",
            "json",
            str(out),
        )
    )["streams"]
    video, audio = streams
    assert (video["codec_type"], audio["codec_type"]) == ("video", "audio")
    timestamps = json.loads(
        run(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp_time",
            "-of",
            "json",
            str(out),
        )
    )["frames"]
    assert len(timestamps) == int(video["nb_read_frames"])
    assert all(
        abs(float(frame["best_effort_timestamp_time"]) - i / 30) < 0.00001
        for i, frame in enumerate(timestamps)
    )
    return (
        int(video["nb_read_frames"]),
        float(video["duration"]),
        float(audio["duration"]),
    )


if __name__ == "__main__":
    print(run("ffmpeg", "-version").splitlines()[0])
    with TemporaryDirectory() as tmp:
        for name, expected in (("cut", 180), ("overlap", 174), ("padded", 180)):
            frames, v, a = probe(Path(tmp), name)
            print(f"{name}: {frames} frames, video={v:.3f}s, audio={a:.3f}s")
            assert (
                frames == expected
                and abs(a - 6) <= 1 / 30
                and abs(v - expected / 30) < 0.001
            )
        frames, v, a = chain_probe(Path(tmp))
        print(f"chain: {frames} frames, video={v:.3f}s, audio={a:.3f}s")
        assert frames == 330 and abs(v - 11) < 0.001 and abs(a - 11) <= 1 / 30

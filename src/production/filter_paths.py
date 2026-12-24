"""FFmpeg reads a filtergraph first and an option value second."""

from pathlib import Path


def graph_path(path: Path) -> str:
    text = path.resolve().as_posix()
    if "\n" in text or "\r" in text:
        raise ValueError("invalid filter path")
    value = "".join("\\" + c if c in ":'\\" else c for c in text)
    return "".join("\\" + c if c in "\\'[],;" else c for c in value)

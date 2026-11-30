"""Downloads a model file once, checks it loads, and keeps it. Shared by the accurate detector and the second opinion.

If a download fails (no internet, a blocked network), that model is skipped for the rest of the session so later
scans don't wait on it again, and nothing half-downloaded is left behind.
"""
from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

_failed: set[str] = set()


def model_loads(path: Path) -> bool:
    try:
        import onnxruntime as ort

        ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        return True
    except Exception:
        return False


def _open(url: str):
    # Try the bundled certificate list first (the bundled Python can't always see the system's, on macOS
    # especially), then the computer's own (needed behind some company or school networks).
    contexts = []
    try:
        import certifi

        contexts.append(ssl.create_default_context(cafile=certifi.where()))
    except ImportError:
        pass
    contexts.append(ssl.create_default_context())
    for i, ctx in enumerate(contexts):
        try:
            return urllib.request.urlopen(url, timeout=30, context=ctx)
        except urllib.error.URLError as e:
            if i == len(contexts) - 1 or not isinstance(e.reason, ssl.SSLError):
                raise


def ensure_model(url: str, dest: Path, label: str,
                 progress: Optional[Callable[[float, str], None]] = None) -> Optional[Path]:
    """`dest` if it's there, else download it from `url` the first time. None if it can't be had."""
    if dest.is_file():
        return dest
    if url in _failed:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    try:
        with _open(url) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                got += len(chunk)
                if progress and total:
                    progress(got / total * 0.99, f"Downloading {label} (one time): {got >> 20} of {total >> 20} MB")
        if not model_loads(part):
            raise RuntimeError("downloaded model file is damaged")
        part.replace(dest)
        return dest
    except Exception as e:
        _failed.add(url)
        print(f"Couldn't download {label}, carrying on without it: {e}", flush=True)
        part.unlink(missing_ok=True)
        return None

"""
llamdrop - download_transport.py
HTTP/wget transport, remote/local size inspection, and progress display helpers.
"""

from __future__ import annotations

import os
import subprocess
import time
import urllib.error
import urllib.request

try:
    from logger import get_logger
except ImportError:
    from modules.logger import get_logger

_log = get_logger(__name__)


def get_remote_file_size(url: str) -> int:
    """Return remote Content-Length in bytes via HEAD request, or 0 on error."""
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return int(resp.headers.get("Content-Length", 0))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        _log.debug("HEAD request failed for %s: %s", url, exc)
        return 0


def get_local_file_size(path: str) -> int:
    """Return local file size in bytes, or 0 if unavailable."""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def format_size(bytes_val: int | float) -> str:
    """Format byte counts into human-readable KB/MB/GB strings."""
    if bytes_val >= 1024 ** 3:
        return f"{bytes_val / 1024**3:.1f}GB"
    if bytes_val >= 1024 ** 2:
        return f"{bytes_val / 1024**2:.1f}MB"
    return f"{bytes_val / 1024:.0f}KB"


def draw_progress(downloaded: int, total: int, speed_bps: int = 0, elapsed_secs: float = 0) -> None:
    """Render an inline terminal progress bar with speed and ETA."""
    if total > 0:
        pct = min(100, int(downloaded / total * 100))
        bar_w = 28
        filled = int(bar_w * pct / 100)
        bar = "█" * filled + "░" * (bar_w - filled)
        dl_str = format_size(downloaded)
        tot_str = format_size(total)
        spd_str = f"{format_size(speed_bps)}/s" if speed_bps > 0 else ""
        eta_str = ""
        if speed_bps > 0 and downloaded < total:
            eta_secs = int((total - downloaded) / speed_bps)
            if eta_secs < 60:
                eta_str = f"  ETA {eta_secs}s"
            else:
                eta_str = f"  ETA {eta_secs // 60}m{eta_secs % 60:02d}s"
        line = f"\r  [{bar}] {pct}%  {dl_str}/{tot_str}  {spd_str}{eta_str}    "
    else:
        dl_str = format_size(downloaded)
        line = f"\r  Downloading... {dl_str}"
    print(line, end="", flush=True)


def _cleanup_partial_file(dest_path: str) -> None:
    """Delete an incomplete file after download interruption."""
    if not os.path.exists(dest_path):
        return
    try:
        os.remove(dest_path)
        print("  ✓ Partial file removed.")
    except OSError as exc:
        _log.warning("Could not remove partial file %s: %s", dest_path, exc)
        print(f"  ⚠ Could not remove partial file — delete manually:\n    {dest_path}")


def _wget_available() -> bool:
    """Return True if the external wget binary is executable."""
    try:
        subprocess.run(["wget", "--version"], capture_output=True, timeout=3, check=False)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _download_with_wget(url: str, dest_path: str) -> tuple[bool, str]:
    """Download a file using wget with resume support."""
    cmd = [
        "wget",
        "-c",
        "--show-progress",
        "--progress=bar:force",
        "-O",
        dest_path,
        url,
    ]
    try:
        print("  Downloading (wget)...")
        result = subprocess.run(cmd, timeout=None, check=False)
        if result.returncode == 0:
            return True, "ok"
        return False, f"wget exited with code {result.returncode}"
    except KeyboardInterrupt:
        print("\n\n  ⚠ Download cancelled.")
        _cleanup_partial_file(dest_path)
        return False, "interrupted"
    except (OSError, subprocess.SubprocessError) as exc:
        _log.warning("wget download failed for %s: %s", url, exc)
        return False, str(exc)


def _download_with_urllib(
    url: str,
    dest_path: str,
    resume_from: int = 0,
    total_size: int = 0,
) -> tuple[bool, str]:
    """Download a file via Python urllib with HTTP Range resume support."""
    headers: dict[str, str] = {}
    mode = "wb"
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"
        mode = "ab"

    try:
        req = urllib.request.Request(url, headers=headers)
        resp = urllib.request.urlopen(req, timeout=30)

        if resume_from > 0 and resp.status == 200:
            mode = "wb"
            downloaded = 0
            print("  ⚠ Server doesn't support resume (200 OK) — restarting download.")
        else:
            downloaded = resume_from

        chunk_size = 65536
        start_time = time.time()
        last_update = start_time

        print("  Downloading...")
        with open(dest_path, mode) as f:
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)

                now = time.time()
                if now - last_update >= 0.5:
                    elapsed = now - start_time
                    speed = int((downloaded - resume_from) / elapsed) if elapsed > 0 else 0
                    draw_progress(downloaded, total_size, speed, elapsed)
                    last_update = now

        draw_progress(downloaded, total_size)
        return True, "ok"
    except KeyboardInterrupt:
        print("\n\n  ⚠ Download cancelled.")
        _cleanup_partial_file(dest_path)
        return False, "interrupted"
    except urllib.error.URLError as exc:
        _log.warning("urllib download failed for %s: %s", url, exc)
        return False, f"Network error: {exc}"
    except OSError as exc:
        _log.warning("I/O error writing %s: %s", dest_path, exc)
        return False, str(exc)

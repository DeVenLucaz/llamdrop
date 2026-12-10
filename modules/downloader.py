"""
llamdrop - downloader.py
Downloads GGUF models from HuggingFace and discovers local GGUF files.
"""

from __future__ import annotations

import os
import threading

try:
    from logger import get_logger
    from validation import sanitize_filename, validate_hf_repo_id
except ImportError:
    from modules.logger import get_logger
    from modules.validation import sanitize_filename, validate_hf_repo_id

try:
    from download_transport import (
        _download_with_urllib,
        _download_with_wget,
        _wget_available,
        draw_progress,
        format_size,
        get_local_file_size,
        get_remote_file_size,
    )
except ImportError:
    from modules.download_transport import (
        _download_with_urllib,
        _download_with_wget,
        _wget_available,
        draw_progress,
        format_size,
        get_local_file_size,
        get_remote_file_size,
    )

# Shared RAM utility — single source of truth (defined in specs.py).
try:
    from specs import read_available_ram_gb as _get_live_ram_gb
except ImportError:
    def _get_live_ram_gb() -> float:
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemAvailable"):
                        return round(int(line.split()[1]) / 1024 / 1024, 2)
        except (OSError, ValueError, IndexError):
            pass
        return 0.0

_log = get_logger(__name__)

HF_BASE = "https://huggingface.co"

SCAN_PATHS = [
    (os.path.expanduser("~/.llamdrop/models"), 1),
    (os.path.expanduser("~/.vernux/models"), 1),
    (os.path.expanduser("~/llama.cpp/models"), 1),
    (os.path.expanduser("~/llama.cpp"), 1),
    (os.path.expanduser("~/llama-cpp-python/models"), 1),
    (os.path.expanduser("~/models"), 2),
    (os.path.expanduser("~/ai"), 2),
    (os.path.expanduser("~/ai/models"), 1),
    (os.path.expanduser("~"), 2),
    (os.path.expanduser("~/storage/shared/Download"), 2),
    (os.path.expanduser("~/storage/shared/Documents"), 2),
    (os.path.expanduser("~/storage/downloads"), 2),
    (os.path.expanduser("~/Downloads"), 2),
    ("/sdcard/Download", 2),
    ("/sdcard/Documents", 2),
]

_PREF_QUANT_ORDER = [
    "Q8_0",
    "Q6_K",
    "Q5_K_M",
    "Q5_K_S",
    "Q5_K",
    "Q4_K_M",
    "Q4_K_S",
    "Q4_K",
    "Q3_K_M",
    "Q3_K",
    "IQ3_M",
    "IQ2_M",
    "Q2_K",
]

__all__ = [
    "HF_BASE",
    "SCAN_PATHS",
    "build_download_url",
    "get_models_dir",
    "smart_pick_variant",
    "get_all_gguf_files",
    "get_downloaded_models",
    "model_is_downloaded",
    "download_model",
    "get_remote_file_size",
    "get_local_file_size",
    "format_size",
    "draw_progress",
    "_wget_available",
    "_download_with_wget",
    "_download_with_urllib",
]


def build_download_url(hf_repo: str, filename: str) -> str:
    """Build a direct HuggingFace resolve URL for a validated repo and GGUF filename."""
    safe_repo = validate_hf_repo_id(hf_repo)
    safe_file = sanitize_filename(filename)
    return f"{HF_BASE}/{safe_repo}/resolve/main/{safe_file}"


def get_models_dir() -> str:
    """Return ~/.llamdrop/models, creating it if needed."""
    models_dir = os.path.join(os.path.expanduser("~/.llamdrop"), "models")
    os.makedirs(models_dir, exist_ok=True)
    return models_dir


def smart_pick_variant(model: dict):
    """Re-check live RAM and pick the best fitting quantization variant."""
    avail_ram = _get_live_ram_gb() - 0.4
    variants = model.get("variants", {})

    if not variants:
        return model.get("_best_variant_key"), model.get("_best_variant")

    for pref in _PREF_QUANT_ORDER:
        if pref in variants:
            v = variants[pref]
            if v.get("min_ram_gb", 99) <= avail_ram:
                return pref, v

    candidates = sorted(variants.items(), key=lambda x: x[1].get("min_ram_gb", 99))
    for key, v in candidates:
        if v.get("min_ram_gb", 99) <= avail_ram:
            return key, v

    if candidates:
        return candidates[0]

    return None, None


def _walk_gguf(base: str, max_depth: int):
    """Recursively yield .gguf file paths under base up to max_depth."""
    try:
        for entry in os.scandir(base):
            try:
                if entry.is_file(follow_symlinks=False):
                    lower = entry.name.lower()
                    if lower.endswith(".gguf") and not entry.name.startswith((".dummy", "_dummy")):
                        yield entry.path
                elif entry.is_dir(follow_symlinks=False) and max_depth > 1:
                    yield from _walk_gguf(entry.path, max_depth - 1)
            except OSError as exc:
                _log.debug("Skipping inaccessible path in %s: %s", base, exc)
    except OSError as exc:
        _log.debug("Cannot scan %s: %s", base, exc)


def get_all_gguf_files() -> list[dict]:
    """Scan common storage paths for existing .gguf files on a background thread."""
    found: dict[str, dict] = {}
    lock = threading.Lock()
    done = threading.Event()

    def _scan() -> None:
        seen_bases = set()
        for base, max_depth in SCAN_PATHS:
            real = os.path.realpath(base)
            if real in seen_bases or not os.path.isdir(base):
                continue
            seen_bases.add(real)
            for fpath in _walk_gguf(base, max_depth):
                with lock:
                    if fpath in found:
                        continue
                try:
                    size = os.path.getsize(fpath)
                    entry = {
                        "filename": os.path.basename(fpath),
                        "path": fpath,
                        "size_gb": round(size / 1024**3, 2),
                        "source": "scan",
                    }
                    with lock:
                        found[fpath] = entry
                except OSError as exc:
                    _log.debug("Could not stat %s: %s", fpath, exc)
        done.set()

    threading.Thread(target=_scan, daemon=True).start()

    last_count = -1
    while not done.wait(timeout=0.2):
        with lock:
            count = len(found)
        if count != last_count:
            print(f"\r  Scanning... {count} found", end="", flush=True)
            last_count = count

    with lock:
        total = len(found)
    print(f"\r  Scanning... {total} found    ")
    return list(found.values())


def get_downloaded_models() -> list[dict]:
    """Return valid GGUF files (>= 50 MB) inside ~/.llamdrop/models/."""
    models_dir = get_models_dir()
    result = []
    min_valid_bytes = 50 * 1024 * 1024
    try:
        for fname in os.listdir(models_dir):
            if not fname.endswith(".gguf") or fname.startswith((".dummy", "_dummy")):
                continue
            fpath = os.path.join(models_dir, fname)
            size = os.path.getsize(fpath)
            if size < min_valid_bytes:
                continue
            result.append({
                "filename": fname,
                "path": fpath,
                "size_gb": round(size / 1024**3, 2),
                "source": "llamdrop",
            })
    except OSError as exc:
        _log.warning("Could not list downloaded models in %s: %s", models_dir, exc)
    return result


def model_is_downloaded(filename: str, min_size_mb: float = 50) -> bool:
    """Return True only if filename exists in models_dir and meets min_size_mb."""
    path = os.path.join(get_models_dir(), filename)
    if not os.path.exists(path):
        return False
    try:
        return (os.path.getsize(path) / (1024 * 1024)) >= min_size_mb
    except OSError:
        return False


def download_model(model: dict, device_profile, on_progress=None) -> tuple[bool, str, str]:
    """Download the best model variant for this device with resume and size verification."""
    hf_repo = model.get("hf_repo", "")
    variant_key, variant = smart_pick_variant(model)

    if variant_key is None or variant is None:
        return False, "", "No compatible variant found for current RAM"

    filename = variant.get("filename", "")
    if not filename:
        return False, "", "No filename found in model entry"

    url = build_download_url(hf_repo, filename)
    dest_dir = get_models_dir()
    dest_path = os.path.join(dest_dir, filename)

    live_ram = _get_live_ram_gb()
    print(f"\n  Model   : {model.get('name')}")
    print(f"  Variant : {variant_key}  (picked for {live_ram}GB RAM available)")
    print(f"  Size    : ~{variant.get('download_size_gb', '?')}GB")
    print(f"  Saving  : {dest_path}")

    min_ram = variant.get("min_ram_gb", 0)
    if min_ram > 0 and live_ram > 0 and min_ram > live_ram:
        print(f"\n  ⚠ WARNING: This variant needs {min_ram}GB RAM but only {live_ram}GB is available.")
        print("  The model may crash or be killed mid-inference.")
        print("  Consider closing other apps or choosing a smaller model.")
        print("\n  Continue anyway? (y/N): ", end="")
        try:
            ans = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            ans = "n"
        if ans != "y":
            return False, "", "Download cancelled — insufficient RAM"

    print("")
    remote_size = get_remote_file_size(url)
    local_size = get_local_file_size(dest_path)

    if local_size > 0 and remote_size > 0:
        if local_size == remote_size:
            print(f"  ✓ Already downloaded ({format_size(local_size)})")
            return True, dest_path, "already_exists"
        if local_size < remote_size:
            print(f"  ↻ Resuming ({format_size(local_size)} of {format_size(remote_size)})")
        else:
            os.remove(dest_path)

    try:
        stat = os.statvfs(dest_dir)
        free_bytes = stat.f_bavail * stat.f_frsize
        needed = remote_size if remote_size > 0 else variant.get("download_size_gb", 4) * 1024**3
        if free_bytes < needed * 1.1:
            return False, "", (
                f"Not enough storage. Need ~{format_size(int(needed))}, "
                f"have {format_size(free_bytes)} free."
            )
    except OSError as exc:
        _log.debug("Storage statvfs skipped for %s: %s", dest_dir, exc)

    max_retries = 5
    success, message = False, ""
    for attempt in range(1, max_retries + 1):
        if attempt > 1:
            print(f"\n  ↻ Retry {attempt}/{max_retries}...")
        if _wget_available():
            success, message = _download_with_wget(url, dest_path)
        else:
            current_local = get_local_file_size(dest_path)
            success, message = _download_with_urllib(url, dest_path, current_local, remote_size)
        if success or message == "interrupted":
            break

    if not success:
        return False, "", message

    final_size = get_local_file_size(dest_path)
    if remote_size > 0 and final_size != remote_size:
        return False, dest_path, (
            f"Download may be incomplete: got {format_size(final_size)}, "
            f"expected {format_size(remote_size)}"
        )

    print(f"\n\n  ✓ Download complete: {format_size(final_size)}")
    return True, dest_path, "ok"

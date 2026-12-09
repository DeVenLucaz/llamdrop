"""
llamdrop - doctor_checks.py
Core environment, binary, RAM, storage, directory, catalog, and network checks.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

try:
    from logger import get_logger
except ImportError:
    from modules.logger import get_logger

_log = get_logger(__name__)

LLAMDROP_DIR = os.path.expanduser("~/.llamdrop")
BIN_DIR = os.path.join(LLAMDROP_DIR, "bin")
MODELS_DIR = os.path.join(LLAMDROP_DIR, "models")
SESSIONS_DIR = os.path.join(LLAMDROP_DIR, "sessions")
MODELS_JSON = os.path.join(LLAMDROP_DIR, "models.json")
GITHUB_CHECK = "https://raw.githubusercontent.com/DeVenLucaz/llamdrop/main/llamdrop.py"

GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
BOLD = "\033[1m"
RESET = "\033[0m"


def _ok(label: str, detail: str = "") -> None:
    d = f"  {detail}" if detail else ""
    print(f"  {GREEN}✓{RESET}  {label}{d}")


def _warn(label: str, detail: str = "", fix: str = "") -> None:
    d = f"  {detail}" if detail else ""
    print(f"  {YELLOW}⚠{RESET}  {label}{d}")
    if fix:
        print(f"     → {fix}")


def _fail(label: str, detail: str = "", fix: str = "") -> None:
    d = f"  {detail}" if detail else ""
    print(f"  {RED}✗{RESET}  {label}{d}")
    if fix:
        print(f"     → {fix}")


def _section(title: str) -> None:
    print(f"\n  {BOLD}{CYAN}{title}{RESET}")
    print(f"  {'─' * 40}")


def check_binary() -> bool:
    """Verify llama-cli binary exists, is executable, and responds to --version/--help."""
    _section("llama.cpp Binary")

    cli_path = os.path.join(BIN_DIR, "llama-cli")
    binary = cli_path if os.path.isfile(cli_path) else None

    if binary:
        if os.access(binary, os.X_OK):
            _ok("llama-cli found", binary)
        else:
            _fail("llama-cli not executable", fix="chmod +x ~/.llamdrop/bin/llama-cli")
            return False
    else:
        sys_cli = shutil.which("llama-cli")
        if sys_cli:
            binary = sys_cli
            _ok("llama-cli found (system)", sys_cli)
        else:
            _fail(
                "llama-cli not found",
                fix="Re-run the installer: curl -sL https://raw.githubusercontent.com/DeVenLucaz/llamdrop/main/install.sh | bash",
            )
            return False

    so_files = []
    if os.path.isdir(BIN_DIR):
        so_files = [f for f in os.listdir(BIN_DIR) if f.endswith(".so")]
    if so_files:
        _ok("Libraries found", f"({len(so_files)} .so files in bin/)")
    else:
        _warn(
            "No .so libraries in bin/",
            fix="May work with system libs — test by running llamdrop and chatting",
        )

    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = BIN_DIR + ":" + env.get("LD_LIBRARY_PATH", "")

    try:
        result = subprocess.run([binary, "--version"], capture_output=True, timeout=5, env=env, text=True, check=False)
        if result.returncode == 0:
            version_line = (result.stdout or result.stderr or "").splitlines()
            ver_str = version_line[0].strip() if version_line else "unknown"
            _ok(f"llama-cli version: {ver_str}")
        else:
            _fail("llama-cli --version returned non-zero")
            if result.stderr:
                for ln in result.stderr.strip().splitlines()[-5:]:
                    print(f"     {RED}{ln}{RESET}")
    except subprocess.TimeoutExpired:
        _warn("llama-cli version check timed out (may still work)")
    except (OSError, subprocess.SubprocessError) as exc:
        _log.warning("llama-cli --version failed: %s", exc)
        _fail("llama-cli failed to run", fix=str(exc))
        return False

    try:
        result = subprocess.run([binary, "--help"], capture_output=True, timeout=8, env=env, text=True, check=False)
        if result.returncode == 0 or "--model" in (result.stdout + result.stderr):
            _ok("llama-cli self-test passed (--help responds)")
        else:
            _warn("llama-cli --help returned unexpected output")
            if result.stderr:
                for ln in result.stderr.strip().splitlines()[-3:]:
                    print(f"     {YELLOW}{ln}{RESET}")
    except subprocess.TimeoutExpired:
        _warn("llama-cli self-test timed out")
    except (OSError, subprocess.SubprocessError) as exc:
        _log.warning("llama-cli self-test failed: %s", exc)
        _fail(
            "llama-cli self-test failed",
            str(exc),
            fix="Binary may be corrupted or wrong architecture — re-run installer",
        )
        return False

    return True


def check_ram() -> float:
    """Inspect /proc/meminfo RAM and swap/zram levels."""
    _section("RAM")
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            lines = f.readlines()

        info: dict[str, int] = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1])

        total_kb = info.get("MemTotal", 0)
        avail_kb = info.get("MemAvailable", 0)
        swap_tot_kb = info.get("SwapTotal", 0)
        swap_free_kb = info.get("SwapFree", 0)
        total_gb = round(total_kb / 1024 / 1024, 1)
        avail_gb = round(avail_kb / 1024 / 1024, 2)
        used_gb = round(total_gb - avail_gb, 1)

        print(f"  Total    : {total_gb} GB")
        print(f"  Used     : {used_gb} GB")
        print(f"  Free     : {avail_gb} GB")

        if swap_tot_kb > 0:
            swap_tot_gb = round(swap_tot_kb / 1024 / 1024, 1)
            swap_free_gb = round(swap_free_kb / 1024 / 1024, 1)
            swap_used_gb = round(swap_tot_gb - swap_free_gb, 1)
            swap_type = "zram" if swap_tot_gb < 4.0 else "swap"
            print(
                f"  {swap_type.capitalize():<9}: {swap_free_gb} GB free / {swap_tot_gb} GB total  "
                f"({swap_used_gb} GB used)"
            )
            if swap_type == "zram":
                effective_gb = round(avail_gb + swap_free_gb * 0.6, 1)
                print(f"  Effective: ~{effective_gb} GB  (RAM + 60% zram weight)")

        if avail_gb < 0.8:
            _fail("Critical — less than 0.8 GB free", fix="Close other apps before chatting")
        elif avail_gb < 1.5:
            _warn("Low RAM — only Tier 1 models recommended", fix="Close background apps to free more RAM")
        elif avail_gb < 3.0:
            _ok("RAM OK — Tier 1 and Tier 2 models available")
        else:
            _ok("RAM good — all tiers available")

        return avail_gb
    except (OSError, ValueError) as exc:
        _log.warning("check_ram failed: %s", exc)
        _fail("Could not read RAM info", str(exc))
        return 0.0


def check_storage() -> float:
    """Check free disk space in LLAMDROP_DIR and summarize downloaded models."""
    _section("Storage")
    try:
        stat = os.statvfs(LLAMDROP_DIR)
        free_gb = round(stat.f_bavail * stat.f_frsize / 1024**3, 1)
        total_gb = round(stat.f_blocks * stat.f_frsize / 1024**3, 1)

        print(f"  Free     : {free_gb} GB")
        print(f"  Total    : {total_gb} GB")

        model_files = []
        if os.path.isdir(MODELS_DIR):
            model_files = [f for f in os.listdir(MODELS_DIR) if f.endswith(".gguf")]
        if model_files:
            total_size = sum(os.path.getsize(os.path.join(MODELS_DIR, f)) for f in model_files)
            print(f"  Models   : {len(model_files)} downloaded ({round(total_size / 1024**3, 1)}GB)")

        if free_gb < 0.5:
            _fail("Critical — less than 0.5GB free", fix="Delete old models: go to My downloaded models")
        elif free_gb < 2.0:
            _warn("Low storage — may not fit new models", fix="Free up space before downloading Tier 2/3 models")
        else:
            _ok("Storage OK")

        return free_gb
    except OSError as exc:
        _log.warning("check_storage failed: %s", exc)
        _fail("Could not check storage", str(exc))
        return 0.0


def check_directories() -> bool:
    """Ensure llamdrop runtime directories exist and are writable."""
    _section("Install Directories")
    dirs = {
        "Install dir": LLAMDROP_DIR,
        "Models dir": MODELS_DIR,
        "Sessions dir": SESSIONS_DIR,
        "Binary dir": BIN_DIR,
    }
    all_ok = True
    for label, path in dirs.items():
        if os.path.isdir(path):
            test_file = os.path.join(path, ".write_test")
            try:
                with open(test_file, "w", encoding="utf-8") as f:
                    f.write("test")
                os.remove(test_file)
                _ok(label, path)
            except OSError as exc:
                _log.warning("Directory %s not writable: %s", path, exc)
                _fail(f"{label} not writable", path, fix=f"chmod 755 {path}")
                all_ok = False
        else:
            try:
                os.makedirs(path, exist_ok=True)
                _ok(f"{label} created", path)
            except OSError as exc:
                _log.warning("Could not create %s: %s", path, exc)
                _fail(f"{label} missing and could not create", path)
                all_ok = False
    return all_ok


def check_models_json() -> bool:
    """Validate ~/.llamdrop/models.json exists and parses cleanly."""
    _section("Model Catalog")
    if not os.path.exists(MODELS_JSON):
        _fail(
            "models.json not found",
            fix="Run: curl -sL https://raw.githubusercontent.com/DeVenLucaz/llamdrop/main/models.json -o ~/.llamdrop/models.json",
        )
        return False

    try:
        with open(MODELS_JSON, encoding="utf-8") as f:
            data = json.load(f)
        version = data.get("version", "unknown")
        models = data.get("models", [])
        updated = data.get("last_updated", "unknown")
        _ok(f"models.json valid — v{version}, {len(models)} models, updated {updated}")
        return True
    except (OSError, json.JSONDecodeError) as exc:
        _fail(
            "models.json is corrupted",
            str(exc),
            fix="Re-download: curl -sL https://raw.githubusercontent.com/DeVenLucaz/llamdrop/main/models.json -o ~/.llamdrop/models.json",
        )
        return False


def check_network() -> tuple[bool, bool]:
    """Verify reachability of GitHub and HuggingFace API."""
    _section("Network")
    github_ok = False
    hf_ok = False

    try:
        req = urllib.request.Request(GITHUB_CHECK, headers={"User-Agent": "llamdrop-doctor/0.5"})
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read(100)
        _ok("GitHub reachable (updates/install work)")
        github_ok = True
    except (urllib.error.URLError, OSError) as exc:
        _fail("Cannot reach GitHub", str(exc), fix="Updates and installer won't work — check your connection")

    try:
        req = urllib.request.Request(
            "https://huggingface.co/api/models?limit=1",
            headers={"User-Agent": "llamdrop-doctor/0.5"},
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read(100)
        _ok("HuggingFace reachable (model downloads/search work)")
        hf_ok = True
    except (urllib.error.URLError, OSError) as exc:
        _fail("Cannot reach HuggingFace", str(exc), fix="Model downloads and HF search won't work — check connection or VPN")

    return github_ok, hf_ok


def check_python() -> bool:
    """Check Python version >= 3.8 and curses availability."""
    _section("Python")
    ver = sys.version_info
    ver_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    if ver.major < 3 or (ver.major == 3 and ver.minor < 8):
        _fail(f"Python {ver_str} — too old (need 3.8+)", fix="pkg install python")
    else:
        _ok(f"Python {ver_str}")

    try:
        import curses  # noqa: F401
        _ok("curses module available")
    except ImportError:
        _fail("curses not available", fix="pkg install python")

    return ver.major == 3 and ver.minor >= 8


def check_termux_storage() -> bool:
    """Check whether Termux shared storage symlink is configured."""
    _section("Termux Storage")
    shared = os.path.expanduser("~/storage/shared")
    if os.path.isdir(shared):
        _ok("Storage permission granted", shared)
        dl = os.path.join(shared, "Download")
        if os.path.isdir(dl):
            _ok("Downloads folder accessible", dl)
        else:
            _warn("Download folder not found inside storage/shared")
        return True

    _warn(
        "Storage permission not granted",
        detail="  Model scanning, chat export to Downloads, and external GGUF detection won't work.",
        fix="Run: termux-setup-storage  (then restart Termux)",
    )
    return False

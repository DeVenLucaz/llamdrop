"""
llamdrop - hw_detect.py
Low-level hardware, OS, RAM, CPU, GPU, and storage detection probes.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess

try:
    from logger import get_logger
    from specs_types import GPUVendor, Platform
except ImportError:
    from modules.logger import get_logger
    from modules.specs_types import GPUVendor, Platform

_log = get_logger(__name__)

_CHIP_MAP = {
    "MT6853": "MediaTek Dimensity 800U",
    "MT6853V": "MediaTek Dimensity 800U",
    "MT6877": "MediaTek Dimensity 900",
    "MT6877V": "MediaTek Dimensity 900",
    "MT6879": "MediaTek Dimensity 1080",
    "MT6883": "MediaTek Dimensity 1000+",
    "MT6885": "MediaTek Dimensity 1000+",
    "MT6889": "MediaTek Dimensity 1000+",
    "MT6891": "MediaTek Dimensity 1100",
    "MT6893": "MediaTek Dimensity 1200",
    "MT6895": "MediaTek Dimensity 8100",
    "MT6897": "MediaTek Dimensity 9200",
    "MT6983": "MediaTek Dimensity 9000",
    "MT6985": "MediaTek Dimensity 9200+",
    "MT6989": "MediaTek Dimensity 9300",
    "MT6768": "MediaTek Helio G85",
    "MT6769": "MediaTek Helio G85",
    "MT6771": "MediaTek Helio P60",
    "MT6775": "MediaTek Helio P90",
    "MT6785": "MediaTek Helio G90T",
    "MT6833": "MediaTek Dimensity 700",
    "MT6781": "MediaTek Helio G96",
    "SM8650": "Snapdragon 8 Gen 3",
    "SM8550": "Snapdragon 8 Gen 2",
    "SM8475": "Snapdragon 8+ Gen 1",
    "SM8450": "Snapdragon 8 Gen 1",
    "SM8350": "Snapdragon 888",
    "SM8250": "Snapdragon 865",
    "SM7450": "Snapdragon 7 Gen 1",
    "SM7325": "Snapdragon 778G",
    "SM6375": "Snapdragon 695",
    "SM6225": "Snapdragon 680",
    "Exynos 2400": "Samsung Exynos 2400",
    "Exynos 2200": "Samsung Exynos 2200",
    "Exynos 1380": "Samsung Exynos 1380",
    "Kirin 9000": "HiSilicon Kirin 9000",
    "Kirin 990": "HiSilicon Kirin 990",
}

_CHIP_BIG_CORES = {
    "MediaTek Dimensity 800U": 2,
    "MediaTek Dimensity 700": 2,
    "MediaTek Dimensity 900": 2,
    "MediaTek Dimensity 1000+": 4,
    "MediaTek Dimensity 1080": 2,
    "MediaTek Dimensity 1100": 4,
    "MediaTek Dimensity 1200": 4,
    "MediaTek Dimensity 8100": 4,
    "MediaTek Dimensity 9000": 4,
    "MediaTek Dimensity 9200": 4,
    "MediaTek Dimensity 9200+": 4,
    "MediaTek Dimensity 9300": 4,
    "MediaTek Helio G85": 2,
    "MediaTek Helio G90T": 2,
    "MediaTek Helio G96": 2,
    "MediaTek Helio P60": 4,
    "MediaTek Helio P90": 2,
    "Snapdragon 8 Gen 3": 4,
    "Snapdragon 8 Gen 2": 4,
    "Snapdragon 8+ Gen 1": 4,
    "Snapdragon 8 Gen 1": 4,
    "Snapdragon 888": 4,
    "Snapdragon 865": 4,
    "Snapdragon 7 Gen 1": 4,
    "Snapdragon 778G": 4,
    "Snapdragon 695": 2,
    "Snapdragon 680": 4,
    "Samsung Exynos 2400": 4,
    "Samsung Exynos 2200": 4,
    "Samsung Exynos 1380": 4,
    "HiSilicon Kirin 9000": 4,
    "HiSilicon Kirin 990": 4,
}


def detect_platform() -> str:
    """Detect the current host platform identifier."""
    if os.path.isdir("/data/data/com.termux"):
        return Platform.TERMUX
    try:
        with open("/proc/device-tree/model", "r", encoding="utf-8", errors="replace") as f:
            if "Raspberry Pi" in f.read():
                return Platform.RASPBERRY_PI
    except OSError:
        pass
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as f:
            cpuinfo = f.read()
            if "Raspberry Pi" in cpuinfo or "BCM2" in cpuinfo:
                return Platform.RASPBERRY_PI
    except OSError:
        pass
    if os.path.exists("/etc/arch-release"):
        return Platform.ARCH
    if os.path.exists("/etc/fedora-release"):
        return Platform.FEDORA
    if os.path.exists("/etc/debian_version"):
        return Platform.DEBIAN
    if platform.system() == "Linux":
        return Platform.LINUX
    return Platform.UNKNOWN


def _detect_ram() -> dict:
    """Read RAM and swap metrics from /proc/meminfo."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            lines = f.readlines()
        mem: dict[str, int] = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                mem[parts[0].rstrip(":")] = int(parts[1])
        total_gb = round(mem.get("MemTotal", 0) / 1024 / 1024, 1)
        avail_gb = round(mem.get("MemAvailable", 0) / 1024 / 1024, 1)
        swap_free_kb = mem.get("SwapFree", 0)
        swap_free_gb = round(min(swap_free_kb, 1536 * 1024) / 1024 / 1024, 1)
        effective_gb = round(avail_gb + swap_free_gb * 0.6, 1)
        return {
            "total_gb": total_gb,
            "avail_gb": avail_gb,
            "effective_gb": effective_gb,
            "swap_free_gb": swap_free_gb,
        }
    except (OSError, ValueError) as exc:
        _log.warning("RAM detection failed: %s", exc)
        return {
            "total_gb": 0.0,
            "avail_gb": 0.0,
            "effective_gb": 0.0,
            "swap_free_gb": 0.0,
            "error": str(exc),
        }


def read_ram_full() -> dict:
    """Return total, available, used, percentage, swap, and effective RAM stats."""
    ram = _detect_ram()
    total = ram.get("total_gb", 0.0)
    avail = ram.get("avail_gb", 0.0)
    used = round(total - avail, 1)
    pct = int((used / total) * 100) if total > 0 else 0
    return {
        "total_gb": total,
        "avail_gb": avail,
        "used_gb": used,
        "used_pct": pct,
        "swap_free_gb": ram.get("swap_free_gb", 0.0),
        "effective_gb": ram.get("effective_gb", 0.0),
    }


def read_available_ram_gb() -> float:
    """Return current available RAM in GB."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable"):
                    kb = int(line.split()[1])
                    return round(kb / 1024 / 1024, 2)
    except (OSError, ValueError, IndexError) as exc:
        _log.debug("Could not read available RAM: %s", exc)
    return 0.0


def _match_chip_name(hw_code: str) -> str | None:
    """Map an SoC hardware code string to a friendly chip name."""
    upper = hw_code.upper()
    for code, name in _CHIP_MAP.items():
        if upper.startswith(code.upper()):
            return name
    for code, name in _CHIP_MAP.items():
        if code.upper() in upper or upper in code.upper():
            return name
    return None


def _detect_cpu(plat: str) -> dict:
    """Detect CPU model, core count, architecture, instruction flags, and big cores."""
    try:
        arch = platform.machine()
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        lines = content.splitlines()
        cores = content.count("processor\t:") or content.count("processor :") or 1

        model = "Unknown"
        for line in lines:
            if "Hardware" in line and ":" in line:
                model = line.split(":", 1)[1].strip()
                break
            if "model name" in line and ":" in line:
                model = line.split(":", 1)[1].strip()
                break

        if plat == Platform.TERMUX:
            try:
                res = subprocess.run(
                    ["getprop", "ro.hardware"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                matched = _match_chip_name(res.stdout.strip()) if res.stdout.strip() else None
                if matched:
                    model = matched
            except (OSError, subprocess.SubprocessError) as exc:
                _log.debug("getprop ro.hardware failed: %s", exc)

        friendly = _CHIP_MAP.get(model) or _match_chip_name(model)
        if friendly and (model in _CHIP_MAP or any(model.startswith(c) for c in _CHIP_MAP)):
            model = friendly

        flags = []
        for line in lines:
            if line.startswith("flags") and ":" in line:
                raw = line.split(":", 1)[1].strip().lower()
                for flag in ["avx512f", "avx2", "avx", "sse4_2", "neon"]:
                    if flag in raw:
                        flags.append(flag)
                break
            if line.startswith("Features") and ":" in line:
                raw = line.split(":", 1)[1].strip().lower()
                if "neon" in raw or "asimd" in raw:
                    flags.append("neon")
                break

        if ("aarch64" in arch or "arm64" in arch) and "neon" not in flags:
            flags.append("neon")

        big_cores = _CHIP_BIG_CORES.get(model, 0)
        return {
            "model": model,
            "cores": cores,
            "arch": arch,
            "flags": flags,
            "big_cores": big_cores,
        }
    except (OSError, ValueError) as exc:
        _log.warning("CPU detection failed: %s", exc)
        return {
            "model": "Unknown",
            "cores": 1,
            "arch": platform.machine(),
            "flags": [],
            "big_cores": 0,
            "error": str(exc),
        }


def _detect_gpu(plat: str) -> dict:
    """Detect GPU vendor, model, VRAM, and usability for llama.cpp offload."""
    if plat == Platform.TERMUX:
        egl = ""
        try:
            res = subprocess.run(
                ["getprop", "ro.hardware.egl"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            egl = res.stdout.strip().lower()
        except (OSError, subprocess.SubprocessError) as exc:
            _log.debug("getprop ro.hardware.egl failed: %s", exc)

        if "mali" in egl:
            return {
                "vendor": GPUVendor.MALI,
                "model": f"ARM Mali ({egl})",
                "vram_mb": 0,
                "usable": False,
                "note": "Mali Vulkan is SLOWER than CPU for LLM — GPU disabled",
            }
        if "adreno" in egl or "qcom" in egl:
            return {
                "vendor": GPUVendor.ADRENO,
                "model": f"Adreno ({egl})",
                "vram_mb": 0,
                "usable": False,
                "note": "Adreno Vulkan crashes in llama.cpp — GPU disabled",
            }
        return {
            "vendor": GPUVendor.NONE,
            "model": egl or "Unknown Android GPU",
            "vram_mb": 0,
            "usable": False,
            "note": "Android GPU: CPU-only is the safe default",
        }

    if shutil.which("nvidia-smi"):
        try:
            res = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                line = res.stdout.strip().splitlines()[0]
                parts = line.split(",")
                gpu_name = parts[0].strip() if parts else "NVIDIA GPU"
                vram_str = parts[1].strip() if len(parts) > 1 else "0 MiB"
                first_tok = vram_str.split()[0] if vram_str.split() else "0"
                vram_mb = int(first_tok) if first_tok.isdigit() else 0
                return {
                    "vendor": GPUVendor.NVIDIA,
                    "model": gpu_name,
                    "vram_mb": vram_mb,
                    "usable": True,
                    "note": f"NVIDIA CUDA — {vram_mb}MB VRAM",
                }
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            _log.debug("nvidia-smi probe failed: %s", exc)

    if shutil.which("rocm-smi") and plat != Platform.WSL:
        try:
            res = subprocess.run(
                ["rocm-smi", "--showmeminfo", "vram"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                vram_mb = 0
                for line in res.stdout.splitlines():
                    if "vram total memory" in line.lower():
                        for part in line.split():
                            if part.isdigit():
                                vram_mb = int(part) // 1024
                                break
                return {
                    "vendor": GPUVendor.AMD_ROCM,
                    "model": "AMD GPU (ROCm)",
                    "vram_mb": vram_mb,
                    "usable": True,
                    "note": "AMD ROCm — GPU offload available",
                }
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            _log.debug("rocm-smi probe failed: %s", exc)

    if shutil.which("lspci"):
        try:
            res = subprocess.run(["lspci"], capture_output=True, text=True, timeout=10, check=False)
            lspci_out = res.stdout.lower()
            if "arc" in lspci_out and "intel" in lspci_out:
                return {
                    "vendor": GPUVendor.INTEL_ARC,
                    "model": "Intel Arc",
                    "vram_mb": 0,
                    "usable": True,
                    "note": "Intel Arc — IPEX-LLM or Vulkan",
                }
            if any(kw in lspci_out for kw in ("amd", "radeon", "ati")):
                return {
                    "vendor": GPUVendor.AMD_VULKAN,
                    "model": "AMD GPU (Vulkan)",
                    "vram_mb": 0,
                    "usable": True,
                    "note": "AMD Vulkan — ROCm not available",
                }
            if "intel" in lspci_out and ("vga" in lspci_out or "display" in lspci_out):
                return {
                    "vendor": GPUVendor.INTEL_IGPU,
                    "model": "Intel iGPU",
                    "vram_mb": 0,
                    "usable": True,
                    "note": "Intel iGPU Vulkan — 4–6× speedup over CPU",
                }
        except (OSError, subprocess.SubprocessError) as exc:
            _log.debug("lspci probe failed: %s", exc)

    return {
        "vendor": GPUVendor.NONE,
        "model": "None",
        "vram_mb": 0,
        "usable": False,
        "note": "No GPU detected — CPU only",
    }


def _detect_android_meta() -> dict:
    """Read Android API level, device model, and SoC name via getprop."""
    try:
        api_r = subprocess.run(["getprop", "ro.build.version.sdk"], capture_output=True, text=True, timeout=5, check=False)
        model_r = subprocess.run(["getprop", "ro.product.model"], capture_output=True, text=True, timeout=5, check=False)
        soc_r = subprocess.run(["getprop", "ro.hardware"], capture_output=True, text=True, timeout=5, check=False)
        api_str = api_r.stdout.strip()
        return {
            "api": int(api_str) if api_str.isdigit() else 0,
            "model": model_r.stdout.strip(),
            "soc": soc_r.stdout.strip(),
        }
    except (OSError, subprocess.SubprocessError) as exc:
        _log.debug("Android metadata detection failed: %s", exc)
        return {"api": 0, "model": "", "soc": ""}


def _detect_storage() -> dict:
    """Return free and total storage in GB for the user's home directory."""
    try:
        stat = os.statvfs(os.path.expanduser("~"))
        free_gb = round((stat.f_bavail * stat.f_frsize) / 1024**3, 1)
        total_gb = round((stat.f_blocks * stat.f_frsize) / 1024**3, 1)
        return {"free_gb": free_gb, "total_gb": total_gb}
    except OSError as exc:
        _log.warning("Storage detection failed: %s", exc)
        return {"free_gb": 0.0, "total_gb": 0.0, "error": str(exc)}

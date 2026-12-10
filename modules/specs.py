"""
llamdrop - specs.py
Smart device-aware spec classification, backend selection, and profile builder.
"""

from __future__ import annotations

import os
import platform

try:
    from hw_detect import (
        _detect_android_meta,
        _detect_cpu,
        _detect_gpu,
        _detect_ram,
        _detect_storage,
        detect_platform,
        read_available_ram_gb,
        read_ram_full,
    )
    from specs_format import (
        format_device_profile,
        format_model_recommendations,
        recommend_models,
    )
    from specs_types import (
        Backend,
        DeviceProfile,
        GPUVendor,
        ModelRecommendation,
        Platform,
        Tier,
    )
except ImportError:
    from modules.hw_detect import (
        _detect_android_meta,
        _detect_cpu,
        _detect_gpu,
        _detect_ram,
        _detect_storage,
        detect_platform,
        read_available_ram_gb,
        read_ram_full,
    )
    from modules.specs_format import (
        format_device_profile,
        format_model_recommendations,
        recommend_models,
    )
    from modules.specs_types import (
        Backend,
        DeviceProfile,
        GPUVendor,
        ModelRecommendation,
        Platform,
        Tier,
    )

__all__ = [
    "Platform",
    "Tier",
    "Backend",
    "GPUVendor",
    "DeviceProfile",
    "ModelRecommendation",
    "detect_platform",
    "read_ram_full",
    "read_available_ram_gb",
    "classify_tier",
    "select_backend",
    "select_gpu_layers",
    "select_threads",
    "select_ctx_size",
    "select_batch_size",
    "select_mmap",
    "select_flash_attn",
    "select_mlock",
    "recommend_models",
    "build_device_profile",
    "build_runtime_flags",
    "format_device_profile",
    "format_model_recommendations",
    "dp_get",
    "dp_ram_avail_gb",
    "dp_ram_total_gb",
    "dp_cpu_name",
    "dp_threads",
    "dp_ctx",
    "dp_batch",
    "dp_tier",
]


def classify_tier(ram_total_gb: float) -> str:
    """Classify device tier based on total RAM."""
    if ram_total_gb < 2:
        return Tier.MICRO
    if ram_total_gb < 4:
        return Tier.LOW
    if ram_total_gb < 6:
        return Tier.LOW_MID
    if ram_total_gb < 12:
        return Tier.MID
    return Tier.HIGH


def select_backend(plat: str, gpu_vendor: str, gpu_usable: bool, cpu_flags: list) -> tuple[str, str]:
    """Select the optimal llama.cpp backend and explanation string."""
    if plat == Platform.TERMUX:
        return (
            Backend.LLAMA_CPP_TERMUX_PKG,
            "Termux: pkg install llama-cpp (CPU only — Android GPU not viable)",
        )
    if gpu_vendor == GPUVendor.NVIDIA and gpu_usable:
        return Backend.LLAMA_CPP_CUDA, "NVIDIA GPU detected — CUDA build for maximum performance"
    if gpu_vendor == GPUVendor.AMD_ROCM and gpu_usable:
        return Backend.LLAMA_CPP_ROCM, "AMD GPU with ROCm detected — HIP/ROCm build"
    if gpu_vendor == GPUVendor.AMD_VULKAN and gpu_usable:
        return Backend.LLAMA_CPP_VULKAN, "AMD GPU (Vulkan) — ROCm not available, using Vulkan build"
    if gpu_vendor == GPUVendor.INTEL_ARC and gpu_usable:
        return Backend.IPEX_LLM, "Intel Arc GPU — IPEX-LLM recommended, Vulkan as fallback"
    if gpu_vendor == GPUVendor.INTEL_IGPU and gpu_usable:
        return Backend.LLAMA_CPP_VULKAN, "Intel iGPU — Vulkan gives 4–6× speedup over CPU"
    if "avx512f" in cpu_flags:
        return Backend.LLAMA_CPP_CPU, "CPU only — using AVX-512 optimised build"
    if "avx2" in cpu_flags:
        return Backend.LLAMA_CPP_CPU, "CPU only — using AVX2 optimised build"
    return Backend.LLAMA_CPP_CPU, "CPU only — using generic build (no AVX2 detected)"


def select_gpu_layers(gpu_usable: bool) -> int:
    """Return --n-gpu-layers value (999 if GPU usable, else 0)."""
    return 999 if gpu_usable else 0


def select_threads(cpu_arch: str, cpu_cores: int, cpu_big_cores: int, cpu_model: str) -> int:
    """Return optimal inference thread count for the CPU topology."""
    arch = cpu_arch.lower()
    if "x86" in arch:
        return min(cpu_cores, 16)
    if "aarch64" in arch or "arm" in arch:
        if cpu_big_cores > 0:
            return max(1, min(cpu_big_cores, cpu_cores))
        return max(1, min(4, cpu_cores // 2))
    return max(1, min(4, cpu_cores // 2))


def select_ctx_size(tier: str) -> int:
    """Return default context window tokens for the device tier."""
    return {
        Tier.MICRO: 512,
        Tier.LOW: 1024,
        Tier.LOW_MID: 1024,
        Tier.MID: 2048,
        Tier.HIGH: 4096,
    }.get(tier, 2048)


def select_batch_size(tier: str) -> int:
    """Return default prompt batch size for the device tier."""
    return {
        Tier.MICRO: 64,
        Tier.LOW: 128,
        Tier.LOW_MID: 128,
        Tier.MID: 256,
        Tier.HIGH: 512,
    }.get(tier, 256)


def select_mmap(plat: str) -> bool:
    """Disable mmap on Android/Termux where kernel paging can crash."""
    return plat != Platform.TERMUX


def select_flash_attn(backend: str) -> bool:
    """Enable flash attention only on CUDA backends."""
    return backend in (Backend.LLAMA_CPP_CUDA,)


def select_mlock(ram_total_gb: float, tier: str) -> bool:
    """Enable mlock only on high-RAM hosts (>=16 GB, HIGH tier)."""
    return ram_total_gb >= 16 and tier == Tier.HIGH


def build_device_profile() -> DeviceProfile:
    """Run all hardware probes, classify tier/backend, and return a DeviceProfile."""
    p = DeviceProfile()
    errors: list[str] = []

    p.platform = detect_platform()

    ram = _detect_ram()
    p.ram_total_gb = ram.get("total_gb", 0.0)
    p.ram_avail_gb = ram.get("avail_gb", 0.0)
    p.ram_effective_gb = ram.get("effective_gb", 0.0)
    p.swap_free_gb = ram.get("swap_free_gb", 0.0)
    if "error" in ram:
        errors.append(f"RAM detection: {ram['error']}")

    cpu = _detect_cpu(p.platform)
    p.cpu_model = cpu.get("model", "Unknown")
    p.cpu_cores = cpu.get("cores", 1)
    p.cpu_arch = cpu.get("arch", platform.machine())
    p.cpu_flags = cpu.get("flags", [])
    p.cpu_big_cores = cpu.get("big_cores", 0)
    if "error" in cpu:
        errors.append(f"CPU detection: {cpu['error']}")

    gpu = _detect_gpu(p.platform)
    p.gpu_vendor = gpu.get("vendor", GPUVendor.NONE)
    p.gpu_model = gpu.get("model", "Unknown")
    p.gpu_vram_mb = gpu.get("vram_mb", 0)
    p.gpu_usable = gpu.get("usable", False)
    p.gpu_note = gpu.get("note", "")

    if p.platform == Platform.TERMUX:
        android = _detect_android_meta()
        p.android_api = android.get("api", 0)
        p.android_model = android.get("model", "")
        p.android_soc = android.get("soc", "")

    storage = _detect_storage()
    p.storage_free_gb = storage.get("free_gb", 0.0)
    p.storage_total_gb = storage.get("total_gb", 0.0)

    p.tier = classify_tier(p.ram_total_gb)
    p.backend, p.backend_reason = select_backend(
        p.platform,
        p.gpu_vendor,
        p.gpu_usable,
        p.cpu_flags,
    )

    p.gpu_layers = select_gpu_layers(p.gpu_usable)
    p.threads = select_threads(p.cpu_arch, p.cpu_cores, p.cpu_big_cores, p.cpu_model)
    p.ctx_size = select_ctx_size(p.tier)
    p.batch_size = select_batch_size(p.tier)
    p.use_mmap = select_mmap(p.platform)
    p.use_flash_attn = select_flash_attn(p.backend)
    p.use_mlock = select_mlock(p.ram_total_gb, p.tier)

    p.errors = errors
    return p


def build_runtime_flags(profile: DeviceProfile, model_path: str = "") -> dict:
    """Build llama.cpp CLI flags dict for a DeviceProfile and optional model_path."""
    flags: dict = {
        "--threads": profile.threads,
        "--ctx-size": profile.ctx_size,
        "--batch-size": profile.batch_size,
        "--n-gpu-layers": profile.gpu_layers,
    }
    if not profile.use_mmap:
        flags["--no-mmap"] = True
    if profile.use_flash_attn:
        flags["--flash-attn"] = True
    if profile.use_mlock:
        flags["--mlock"] = True

    if model_path:
        fname = os.path.basename(model_path)
        if any(f"-IQ{n}_" in fname for n in ("1", "2", "3", "4")):
            flags["--n-gpu-layers"] = 0
            flags["_iq_quant_note"] = "IQ quant detected — Vulkan disabled (CPU only)"

    return flags


def dp_get(profile, key: str, fallback=None):
    """Read a value from either a DeviceProfile dataclass or a legacy dict."""
    if hasattr(profile, key):
        return getattr(profile, key)
    if hasattr(profile, "get"):
        return profile.get(key, fallback)
    return fallback


def dp_ram_avail_gb(profile) -> float:
    """Return effective available RAM in GB."""
    if hasattr(profile, "ram_effective_gb"):
        return profile.ram_effective_gb
    ram = profile.get("ram", {}) if hasattr(profile, "get") else {}
    return ram.get("effective_avail_gb", ram.get("available_gb", 0.0))


def dp_ram_total_gb(profile) -> float:
    """Return total RAM in GB."""
    if hasattr(profile, "ram_total_gb"):
        return profile.ram_total_gb
    ram = profile.get("ram", {}) if hasattr(profile, "get") else {}
    return ram.get("total_gb", 0.0)


def dp_cpu_name(profile) -> str:
    """Return friendly CPU/chip name."""
    if hasattr(profile, "cpu_model"):
        return profile.cpu_model
    cpu = profile.get("cpu", {}) if hasattr(profile, "get") else {}
    return cpu.get("chip", cpu.get("model", "Unknown"))


def dp_threads(profile) -> int:
    """Return optimal thread count."""
    if hasattr(profile, "threads"):
        return profile.threads
    if hasattr(profile, "get"):
        return profile.get("optimal_threads", 2)
    return 2


def dp_ctx(profile) -> int:
    """Return safe context window size in tokens."""
    if hasattr(profile, "ctx_size"):
        return profile.ctx_size
    if hasattr(profile, "get"):
        return profile.get("safe_context", 1024)
    return 1024


def dp_batch(profile) -> int:
    """Return safe batch size."""
    if hasattr(profile, "batch_size"):
        return profile.batch_size
    if hasattr(profile, "get"):
        return profile.get("safe_batch", 128)
    return 128


def dp_tier(profile) -> str:
    """Return device tier string."""
    if hasattr(profile, "tier"):
        return profile.tier
    if hasattr(profile, "get"):
        return profile.get("device_class", Tier.LOW)
    return Tier.LOW


if __name__ == "__main__":
    print("\nRunning llamdrop device detection...\n")
    _profile = build_device_profile()
    print(format_device_profile(_profile))
    print(format_model_recommendations(_profile))

"""
llamdrop - specs_types.py
Constants and dataclasses for device profiling and model recommendations.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class Platform:
    TERMUX = "termux"
    RASPBERRY_PI = "raspberry_pi"
    ARCH = "arch"
    FEDORA = "fedora"
    DEBIAN = "debian"
    LINUX = "linux"
    WSL = "wsl"
    UNKNOWN = "unknown"


class Tier:
    MICRO = "micro"
    LOW = "low"
    LOW_MID = "low_mid"
    MID = "mid"
    HIGH = "high"


class Backend:
    LLAMA_CPP_TERMUX_PKG = "llama_cpp_termux_pkg"
    LLAMA_CPP_CPU = "llama_cpp_cpu"
    LLAMA_CPP_CUDA = "llama_cpp_cuda"
    LLAMA_CPP_ROCM = "llama_cpp_rocm"
    LLAMA_CPP_VULKAN = "llama_cpp_vulkan"
    IPEX_LLM = "ipex_llm"


class GPUVendor:
    NONE = "none"
    MALI = "mali"
    ADRENO = "adreno"
    NVIDIA = "nvidia"
    AMD_ROCM = "amd_rocm"
    AMD_VULKAN = "amd_vulkan"
    INTEL_ARC = "intel_arc"
    INTEL_IGPU = "intel_igpu"


@dataclass
class DeviceProfile:
    platform: str = Platform.UNKNOWN

    ram_total_gb: float = 0.0
    ram_avail_gb: float = 0.0
    ram_effective_gb: float = 0.0
    swap_free_gb: float = 0.0

    cpu_model: str = "Unknown"
    cpu_cores: int = 1
    cpu_arch: str = ""
    cpu_flags: list = field(default_factory=list)
    cpu_big_cores: int = 0

    gpu_vendor: str = GPUVendor.NONE
    gpu_model: str = "Unknown"
    gpu_vram_mb: int = 0
    gpu_usable: bool = False
    gpu_note: str = ""

    storage_free_gb: float = 0.0
    storage_total_gb: float = 0.0

    tier: str = Tier.LOW
    backend: str = Backend.LLAMA_CPP_CPU
    backend_reason: str = ""

    threads: int = 2
    ctx_size: int = 2048
    batch_size: int = 256
    gpu_layers: int = 0
    use_mmap: bool = True
    use_flash_attn: bool = False
    use_mlock: bool = False

    android_api: int = 0
    android_model: str = ""
    android_soc: str = ""

    errors: list = field(default_factory=list)


@dataclass
class ModelRecommendation:
    name: str
    hf_repo: str
    filename: str
    size_gb: float
    quant: str
    why: str
    primary: bool = False

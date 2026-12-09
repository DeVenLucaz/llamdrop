"""
llamdrop - specs_format.py
Model recommendations and human-readable device profile formatting.
"""

from __future__ import annotations

try:
    from specs_types import (
        Backend,
        DeviceProfile,
        GPUVendor,
        ModelRecommendation,
        Platform,
        Tier,
    )
except ImportError:
    from modules.specs_types import (
        Backend,
        DeviceProfile,
        GPUVendor,
        ModelRecommendation,
        Platform,
        Tier,
    )

_MODEL_RECS: dict[str, list[ModelRecommendation]] = {
    Tier.MICRO: [
        ModelRecommendation(
            "Qwen3 0.5B",
            "Qwen/Qwen3-0.5B-GGUF",
            "qwen3-0.5b-q4_k_m.gguf",
            0.4,
            "Q4_K_M",
            "Only model that fits in <2GB RAM",
            primary=True,
        ),
        ModelRecommendation(
            "Gemma 3 1B",
            "bartowski/gemma-3-1b-it-GGUF",
            "gemma-3-1b-it-Q4_K_M.gguf",
            0.8,
            "Q4_K_M",
            "Slightly larger, better quality",
        ),
    ],
    Tier.LOW: [
        ModelRecommendation(
            "Qwen3 1.7B",
            "Qwen/Qwen3-1.7B-GGUF",
            "qwen3-1.7b-q4_k_m.gguf",
            1.1,
            "Q4_K_M",
            "Best quality for 2–4GB RAM",
            primary=True,
        ),
        ModelRecommendation(
            "SmolLM2 1.7B",
            "bartowski/SmolLM2-1.7B-Instruct-GGUF",
            "SmolLM2-1.7B-Instruct-Q4_K_M.gguf",
            1.0,
            "Q4_K_M",
            "Very fast, good for simple tasks",
        ),
    ],
    Tier.LOW_MID: [
        ModelRecommendation(
            "Phi-4-mini 3.8B",
            "bartowski/Phi-4-mini-instruct-GGUF",
            "Phi-4-mini-instruct-Q4_K_M.gguf",
            2.5,
            "Q4_K_M",
            "Best quality/size — 68.5 MMLU, punches above weight",
            primary=True,
        ),
        ModelRecommendation(
            "Qwen3 1.7B",
            "Qwen/Qwen3-1.7B-GGUF",
            "qwen3-1.7b-q4_k_m.gguf",
            1.1,
            "Q4_K_M",
            "Safer choice if RAM is tight",
        ),
    ],
    Tier.MID: [
        ModelRecommendation(
            "Qwen3 4B",
            "Qwen/Qwen3-4B-GGUF",
            "qwen3-4b-q4_k_m.gguf",
            3.2,
            "Q4_K_M",
            "Excellent reasoning, strong code — best for your device",
            primary=True,
        ),
        ModelRecommendation(
            "Phi-4-mini 3.8B",
            "bartowski/Phi-4-mini-instruct-GGUF",
            "Phi-4-mini-instruct-Q4_K_M.gguf",
            2.5,
            "Q4_K_M",
            "Slightly smaller, very high quality — great alternative",
        ),
    ],
    Tier.HIGH: [
        ModelRecommendation(
            "Llama 3.1 8B",
            "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF",
            "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
            5.0,
            "Q4_K_M",
            "Solid all-rounder — strong reasoning and instruction following",
            primary=True,
        ),
        ModelRecommendation(
            "Qwen3 4B (Q5)",
            "Qwen/Qwen3-4B-GGUF",
            "qwen3-4b-q5_k_m.gguf",
            3.9,
            "Q5_K_M",
            "Higher quality quant of Qwen3 4B",
        ),
        ModelRecommendation(
            "DeepSeek R1 7B",
            "bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF",
            "DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
            4.7,
            "Q4_K_M",
            "Strong reasoning/math model",
        ),
    ],
}

_TIER_LABELS = {
    Tier.MICRO: "Micro",
    Tier.LOW: "Low",
    Tier.LOW_MID: "Low-Mid",
    Tier.MID: "Mid",
    Tier.HIGH: "High",
}

_BACKEND_LABELS = {
    Backend.LLAMA_CPP_TERMUX_PKG: "llama.cpp (Termux pkg)",
    Backend.LLAMA_CPP_CPU: "llama.cpp (CPU)",
    Backend.LLAMA_CPP_CUDA: "llama.cpp (CUDA)",
    Backend.LLAMA_CPP_ROCM: "llama.cpp (ROCm/HIP)",
    Backend.LLAMA_CPP_VULKAN: "llama.cpp (Vulkan)",
    Backend.IPEX_LLM: "IPEX-LLM",
}


def recommend_models(tier: str, storage_free_gb: float) -> list[ModelRecommendation]:
    """Return model recommendations for tier, filtered by available storage."""
    recs = _MODEL_RECS.get(tier, _MODEL_RECS[Tier.MID])
    result = [
        rec
        for rec in recs
        if not (storage_free_gb > 0 and rec.size_gb > storage_free_gb * 0.85)
    ]
    return result if result else recs


def format_device_profile(profile: DeviceProfile) -> str:
    """Return a multi-line human-readable Device Profile card."""
    width = 60
    lines = [
        "─" * width,
        f"  {'DEVICE PROFILE':^{width - 4}}",
        "─" * width,
    ]

    def row(label: str, value: str) -> None:
        lines.append(f"  {label:<16}  {value}")

    row("Platform", profile.platform.upper())
    row("Arch", profile.cpu_arch or "unknown")

    big_note = f"  ({profile.cpu_big_cores} big cores)" if profile.cpu_big_cores > 0 else ""
    row("CPU", f"{profile.cpu_model}")
    row("CPU cores", f"{profile.cpu_cores}{big_note}")
    if profile.cpu_flags:
        row("CPU flags", " ".join(profile.cpu_flags).upper())

    swap_str = f"  +{profile.swap_free_gb}GB swap/zram" if profile.swap_free_gb > 0 else ""
    row("RAM total", f"{profile.ram_total_gb} GB")
    row(
        "RAM avail",
        f"{profile.ram_avail_gb} GB (effective: {profile.ram_effective_gb} GB){swap_str}",
    )

    gpu_status = "✓ Usable" if profile.gpu_usable else "✗ Disabled"
    row("GPU", f"{profile.gpu_model}")
    row("GPU status", gpu_status)
    if profile.gpu_note:
        row("GPU note", profile.gpu_note)

    row("Storage", f"{profile.storage_free_gb} GB free / {profile.storage_total_gb} GB total")

    if profile.platform == Platform.TERMUX and profile.android_model:
        row("Device", profile.android_model)
        row("Android", f"API {profile.android_api}")
        if profile.android_soc:
            row("SoC", profile.android_soc.upper())

    lines.extend([
        "",
        "─" * width,
        f"  {'CLASSIFICATION & DECISION':^{width - 4}}",
        "─" * width,
    ])
    row("Tier", _TIER_LABELS.get(profile.tier, profile.tier))
    row("Backend", _BACKEND_LABELS.get(profile.backend, profile.backend))
    reason = profile.backend_reason
    row("Reason", reason[: width - 20] if len(reason) > width - 20 else reason)

    lines.extend(["", f"  {'RUNTIME FLAGS':^{width - 4}}", ""])
    row("--threads", str(profile.threads))
    row("--ctx-size", str(profile.ctx_size))
    row("--batch-size", str(profile.batch_size))
    row("--n-gpu-layers", str(profile.gpu_layers))
    row(
        "mmap",
        "ON (model on internal storage)" if profile.use_mmap else "OFF (Android — unreliable)",
    )
    if profile.use_flash_attn:
        row("--flash-attn", "ON")
    if profile.use_mlock:
        row("--mlock", "ON")

    lines.extend(["", "─" * width])

    if profile.errors:
        lines.append("  ⚠ Detection warnings:")
        for err in profile.errors:
            lines.append(f"    • {err}")
        lines.append("")

    return "\n".join(lines)


def format_model_recommendations(profile: DeviceProfile) -> str:
    """Return a formatted model recommendation block for a DeviceProfile."""
    recs = recommend_models(profile.tier, profile.storage_free_gb)
    lines = [
        "",
        f"  Recommended models for your device "
        f"({_TIER_LABELS.get(profile.tier, profile.tier)} tier, "
        f"{profile.ram_total_gb}GB RAM):",
        "",
    ]

    for i, rec in enumerate(recs, 1):
        marker = "★" if rec.primary else " "
        lines.append(f"  {i}. {marker} {rec.name} ({rec.quant})  ~{rec.size_gb}GB")
        lines.append(f"       {rec.why}")
        lines.append(f"       huggingface.co/{rec.hf_repo}")
        lines.append("")

    if not profile.gpu_usable and profile.gpu_vendor != GPUVendor.NONE:
        lines.append(f"  ⚠ Note: Your GPU ({profile.gpu_model}) is NOT used for acceleration.")
        lines.append(f"    {profile.gpu_note}")
        lines.append("    llama.cpp runs on CPU only — this is the correct setup for your device.")
        lines.append("")

    if recs and recs[0].size_gb > profile.storage_free_gb * 0.85:
        lines.append(f"  ⚠ Storage: Only {profile.storage_free_gb}GB free — model may not fit!")
        lines.append("    Free up space before downloading.")
        lines.append("")

    lines.extend([
        "  Quantization guide:",
        "    Q4_K_M = default — best quality/size tradeoff",
        "    Q5_K_M = slightly better quality, ~25% larger",
        "    Q3_K_M = use only if Q4 doesn't fit RAM",
        "    K-quants (Q4_K_M) always beat plain quants (Q4_0)",
        "",
    ])
    return "\n".join(lines)

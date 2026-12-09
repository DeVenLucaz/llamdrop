"""
llamdrop - prompts.py
Prompt template builders and llama-cli response extraction/cleaning.
"""

from __future__ import annotations

_NOISE = (
    "llama_memory",
    "load_backend",
    "llama_",
    "ggml_",
    "build :",
    "model :",
    "modalities :",
    "available commands",
    "/exit",
    "/regen",
    "/clear",
    "/read",
    "/glob",
    "[ Prompt:",
)

_META_LINES = (
    "[ Prompt:",
    "Exiting",
    "llama_print_timings",
    "main: llama_",
)

_PROMPT_MARKERS = [
    "<|im_start|>assistant",
    "<|start_header_id|>assistant<|end_header_id|>\n\n",
    "<start_of_turn>model\n",
    "<|assistant|>\n",
    "<|assistant|>",
]


def _clean(content: str) -> str:
    """Sanitise legacy placeholder strings for prompt building."""
    if content in ("[response above]", "[no response]"):
        return "I responded above."
    return content


def _build_chatml(history: list[dict], system_prompt: str | None = None) -> str:
    parts = []
    if system_prompt:
        parts.append(f"<|im_start|>system\n{system_prompt}<|im_end|>")
    for turn in history:
        role = turn.get("role", "user")
        content = _clean(turn.get("content", ""))
        parts.append(f"<|im_start|>{role}\n{content}<|im_end|>")
    parts.append("<|im_start|>assistant")
    return "\n".join(parts)


def _build_llama3(history: list[dict], system_prompt: str | None = None) -> str:
    parts = ["<|begin_of_text|>"]
    if system_prompt:
        parts.append(
            f"<|start_header_id|>system<|end_header_id|>\n\n{system_prompt}<|eot_id|>"
        )
    for turn in history:
        role = turn.get("role", "user")
        content = _clean(turn.get("content", ""))
        parts.append(
            f"<|start_header_id|>{role}<|end_header_id|>\n\n{content}<|eot_id|>"
        )
    parts.append("<|start_header_id|>assistant<|end_header_id|>\n\n")
    return "".join(parts)


def _build_gemma(history: list[dict], system_prompt: str | None = None) -> str:
    parts = []
    sys_prefix = f"{system_prompt}\n\n" if system_prompt else ""
    first = True
    for turn in history:
        role = turn.get("role", "user")
        content = _clean(turn.get("content", ""))
        if role == "user":
            if first and sys_prefix:
                content = sys_prefix + content
                first = False
            parts.append(f"<start_of_turn>user\n{content}<end_of_turn>")
        else:
            parts.append(f"<start_of_turn>model\n{content}<end_of_turn>")
    parts.append("<start_of_turn>model")
    return "\n".join(parts)


def _build_phi3(history: list[dict], system_prompt: str | None = None) -> str:
    parts = []
    if system_prompt:
        parts.append(f"<|system|>\n{system_prompt}<|end|>")
    for turn in history:
        role = turn.get("role", "user")
        content = _clean(turn.get("content", ""))
        if role == "user":
            parts.append(f"<|user|>\n{content}<|end|>")
        else:
            parts.append(f"<|assistant|>\n{content}<|end|>")
    parts.append("<|assistant|>")
    return "\n".join(parts)


def _build_prompt(
    history: list[dict],
    system_prompt: str | None = None,
    prompt_format: str = "chatml",
) -> str:
    """Build the full prompt string for llama-cli based on the model format."""
    fmt = prompt_format.lower()
    if fmt == "llama3":
        return _build_llama3(history, system_prompt)
    if fmt == "gemma":
        return _build_gemma(history, system_prompt)
    if fmt == "phi3":
        return _build_phi3(history, system_prompt)
    return _build_chatml(history, system_prompt)


def _build_turn(user_content: str, prompt_format: str = "chatml") -> str:
    """Return the formatted string for a single new user turn."""
    fmt = prompt_format.lower()
    cleaned = _clean(user_content)
    if fmt == "llama3":
        return (
            f"<|start_header_id|>user<|end_header_id|>\n\n{cleaned}<|eot_id|>"
            "<|start_header_id|>assistant<|end_header_id|>\n\n"
        )
    if fmt == "gemma":
        return f"<start_of_turn>user\n{cleaned}<end_of_turn>\n<start_of_turn>model\n"
    if fmt == "phi3":
        return f"<|user|>\n{cleaned}<|end|>\n<|assistant|>\n"
    return f"\n<|im_start|>user\n{cleaned}<|im_end|>\n<|im_start|>assistant"


def _build_assistant_turn(assistant_content: str, prompt_format: str = "chatml") -> str:
    """Return the formatted string for a completed assistant turn."""
    fmt = prompt_format.lower()
    cleaned = _clean(assistant_content)
    if fmt == "llama3":
        return f"{cleaned}<|eot_id|>"
    if fmt == "gemma":
        return f"{cleaned}<end_of_turn>\n"
    if fmt == "phi3":
        return f"{cleaned}<|end|>\n"
    return f"\n{cleaned}<|im_end|>"


def _extract_response(raw_output: str) -> str:
    """Extract the model's clean response from raw llama-cli stdout."""
    marker_found = False
    response_text = raw_output

    for marker in _PROMPT_MARKERS:
        if marker in raw_output:
            _, _sep, response_text = raw_output.partition(marker)
            marker_found = True
            break

    if not marker_found:
        lines = []
        for line in raw_output.splitlines():
            stripped = line.rstrip()
            if not stripped:
                continue
            if any(stripped.startswith(p) for p in _META_LINES):
                break
            if any(stripped.startswith(p) for p in _NOISE):
                continue
            lines.append(stripped)
        return "\n".join(lines).strip()

    lines = []
    response_started = False
    for line in response_text.splitlines():
        stripped = line.rstrip()
        if not stripped:
            if response_started:
                lines.append(stripped)
            continue
        if "<|im_start|>" in stripped or "<|im_end|>" in stripped:
            continue
        if any(stripped.startswith(p) for p in _META_LINES):
            break
        if not response_started and any(stripped.startswith(p) for p in _NOISE):
            continue
        response_started = True
        lines.append(stripped)

    return "\n".join(lines).strip()


def _print_response(clean_response: str) -> None:
    """Print the cleaned response to terminal with llamdrop formatting."""
    print("  🦙 ", end="", flush=True)
    for line in clean_response.splitlines():
        print(f"  {line}")
    print("")

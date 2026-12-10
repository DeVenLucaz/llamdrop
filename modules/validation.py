"""
llamdrop - validation.py
Boundary input validation and path traversal guards for repos, URLs, files, and sessions.
"""

from __future__ import annotations

import os
import re
import urllib.parse

_HF_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$")
_SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def validate_hf_repo_id(repo_id: str) -> str:
    """Validate and normalize a HuggingFace 'owner/repo' identifier."""
    if not isinstance(repo_id, str):
        raise ValueError("HuggingFace repo ID must be a string")
    cleaned = repo_id.strip()
    if not cleaned or ".." in cleaned or not _HF_REPO_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid HuggingFace repo ID: {repo_id!r}")
    return cleaned


def validate_https_url(url: str, allowed_hosts: tuple[str, ...] | None = None) -> str:
    """Validate that a URL uses HTTPS and optionally matches an allowed hostname."""
    if not isinstance(url, str):
        raise ValueError("URL must be a string")
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError(f"Invalid URL: {url!r}")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError(f"URL must be a clean HTTPS URL: {url!r}")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError(f"Missing host in URL: {url!r}")
    if allowed_hosts and host not in {h.lower() for h in allowed_hosts}:
        raise ValueError(f"Disallowed host {host!r} in URL")
    if ".." in urllib.parse.unquote(parsed.path).split("/"):
        raise ValueError(f"Path traversal not allowed in URL: {url!r}")
    return cleaned


def validate_hf_url(url: str) -> str:
    """Validate that a URL points strictly to https://huggingface.co/..."""
    return validate_https_url(url, allowed_hosts=("huggingface.co", "www.huggingface.co"))


def sanitize_filename(
    filename: str,
    allowed_extensions: tuple[str, ...] | None = None,
) -> str:
    """Validate a single basename without path separators, traversal, or control chars."""
    if not isinstance(filename, str):
        raise ValueError("Filename must be a string")
    cleaned = filename.strip()
    if (
        not cleaned
        or "\x00" in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or not _SAFE_FILENAME_RE.fullmatch(cleaned)
    ):
        raise ValueError(f"Unsafe filename: {filename!r}")
    if allowed_extensions:
        lower = cleaned.lower()
        if not any(lower.endswith(ext.lower()) for ext in allowed_extensions):
            raise ValueError(f"Disallowed file extension for {filename!r}")
    return cleaned


def validate_session_name(session_name: str) -> str:
    """Validate a saved chat session name (alphanumeric, dot, dash, underscore only)."""
    if not isinstance(session_name, str):
        raise ValueError("Session name must be a string")
    cleaned = session_name.strip()
    if not cleaned or ".." in cleaned or not _SESSION_NAME_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid session name: {session_name!r}")
    return cleaned


def resolve_safe_path(base_dir: str, relative_path: str) -> str:
    """Resolve relative_path inside base_dir and reject path traversal escapes."""
    if not isinstance(relative_path, str) or not relative_path or "\x00" in relative_path:
        raise ValueError("Invalid relative path")
    if os.path.isabs(relative_path):
        raise ValueError(f"Absolute paths are not allowed: {relative_path!r}")
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(os.path.join(real_base, relative_path))
    if os.path.commonpath([real_base, real_target]) != real_base or real_target == real_base:
        raise ValueError(f"Path escapes base directory: {relative_path!r}")
    return real_target

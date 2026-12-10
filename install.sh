#!/usr/bin/env bash
# llamdrop installer
# https://github.com/DeVenLucaz/llamdrop
# License: GPL v3 — Free forever. Cannot be sold.

LLAMDROP_DIR="$HOME/.llamdrop"
BIN_DIR="$LLAMDROP_DIR/bin"
LLAMDROP_REPO="https://github.com/DeVenLucaz/llamdrop"
LLAMDROP_RELEASES_LATEST="${LLAMDROP_REPO}/releases/latest"
LLAMDROP_FALLBACK_TAG="v0.10.4"
LLAMDROP_RAW="https://raw.githubusercontent.com/DeVenLucaz/llamdrop/${LLAMDROP_FALLBACK_TAG}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

banner() {
  echo ""
  echo -e "${BLUE}${BOLD}"
  echo "  ██╗     ██╗      █████╗ ███╗   ███╗██████╗ ██████╗  ██████╗ ██████╗ "
  echo "  ██║     ██║     ██╔══██╗████╗ ████║██╔══██╗██╔══██╗██╔═══██╗██╔══██╗"
  echo "  ██║     ██║     ███████║██╔████╔██║██║  ██║██████╔╝██║   ██║██████╔╝"
  echo "  ██║     ██║     ██╔══██║██║╚██╔╝██║██║  ██║██╔══██╗██║   ██║██╔═══╝ "
  echo "  ███████╗███████╗██║  ██║██║ ╚═╝ ██║██████╔╝██║  ██║╚██████╔╝██║     "
  echo "  ╚══════╝╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝     "
  echo -e "${NC}"
  echo -e "  ${CYAN}Run AI on any device. No PC. No subscription. No struggle.${NC}"
  echo -e "  ${YELLOW}Free forever · GPL v3 · github.com/DeVenLucaz/llamdrop${NC}"
  echo ""
  echo "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo ""
}

info()    { echo -e "  ${CYAN}[•]${NC} $1"; }
success() { echo -e "  ${GREEN}[✓]${NC} $1"; }
warn()    { echo -e "  ${YELLOW}[!]${NC} $1"; }
error()   { echo -e "  ${RED}[✗]${NC} $1"; }
step()    { echo ""; echo -e "  ${BOLD}${BLUE}── $1${NC}"; echo ""; }

detect_platform() {
  ARCH=$(uname -m)
  OS=$(uname -s)

  if [ -d "/data/data/com.termux" ]; then
    PLATFORM="termux"
  elif [ "$OS" = "Linux" ]; then
    if [ -f "/etc/arch-release" ] || grep -qiE "ID=.*arch|ID_LIKE=.*arch|ID=cachyos" /etc/os-release 2>/dev/null; then
      PLATFORM="arch"
    elif [ -f "/etc/fedora-release" ] || grep -qiE "ID=.*fedora|ID_LIKE=.*fedora" /etc/os-release 2>/dev/null; then
      PLATFORM="fedora"
    elif [ -f "/etc/debian_version" ] || grep -qiE "ID=.*(debian|ubuntu)|ID_LIKE=.*(debian|ubuntu)" /etc/os-release 2>/dev/null; then
      PLATFORM="debian"
    else
      PLATFORM="linux"
    fi
  else
    error "Unsupported OS: $OS. llamdrop is focused purely on Linux, Termux, and Raspberry Pi."
    exit 1
  fi

  info "Platform : ${BOLD}$PLATFORM${NC}"
  info "Arch     : ${BOLD}$ARCH${NC}"
}

suggest_package_manager() {
  if [ "$PLATFORM" = "termux" ]; then
    echo "pkg install llama-cpp"
  elif [ "$PLATFORM" = "arch" ]; then
    echo "sudo pacman -S llama-cpp (or via AUR: paru/yay -S llama-cpp)"
  elif [ "$PLATFORM" = "fedora" ]; then
    echo "sudo dnf install llama-cpp"
  else
    echo "sudo apt install llama-cpp"
  fi
}

detect_hardware() {
  # ── Smart hardware detection for backend + binary selection ──────────────
  # Detects GPU vendor, RAM, CPU flags — sets global vars used by get_llama_binary()
  # Key Principle: Android GPU is always 0 layers (Mali Vulkan slower than CPU)

  step "Detecting hardware"

  # ── RAM ──────────────────────────────────────────────────────────────────
  RAM_TOTAL_GB=0
  if [ -f "/proc/meminfo" ]; then
    RAM_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null)
    RAM_TOTAL_GB=$(awk "BEGIN {printf \"%.0f\", $RAM_KB / 1024 / 1024}")
  fi
  info "RAM        : ${BOLD}${RAM_TOTAL_GB} GB${NC}"

  # ── CPU flags (AVX2, AVX512, NEON) ───────────────────────────────────────
  CPU_HAS_AVX2=false
  CPU_HAS_AVX512=false
  CPU_HAS_NEON=false
  if [ -f "/proc/cpuinfo" ]; then
    grep -m1 "^flags" /proc/cpuinfo 2>/dev/null | grep -q "avx2"    && CPU_HAS_AVX2=true
    grep -m1 "^flags" /proc/cpuinfo 2>/dev/null | grep -q "avx512f" && CPU_HAS_AVX512=true
    # aarch64 has NEON by default
    if [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
      CPU_HAS_NEON=true
    fi
  fi

  # ── GPU detection ─────────────────────────────────────────────────────────
  GPU_VENDOR="none"
  GPU_USABLE=false
  GPU_LAYERS=0
  GPU_NOTE=""

  if [ "$PLATFORM" = "termux" ]; then
    # Android: detect GPU but NEVER use it for LLM — always CPU-only
    EGL=$(getprop ro.hardware.egl 2>/dev/null | tr '[:upper:]' '[:lower:]')
    if echo "$EGL" | grep -q "mali"; then
      GPU_VENDOR="mali"
      GPU_NOTE="Mali GPU detected — Vulkan is SLOWER than CPU on Mali, GPU disabled"
    elif echo "$EGL" | grep -q "adreno"; then
      GPU_VENDOR="adreno"
      GPU_NOTE="Adreno GPU detected — Vulkan crashes in llama.cpp on Android, GPU disabled"
    else
      GPU_VENDOR="android_unknown"
      GPU_NOTE="Android GPU: CPU-only is confirmed safe"
    fi
    GPU_USABLE=false
    GPU_LAYERS=0
    warn "GPU        : $GPU_VENDOR — $GPU_NOTE"
    info "GPU layers : 0 (CPU only — correct for all Android devices)"

  else
    # Linux
    if command -v nvidia-smi > /dev/null 2>&1; then
      NVIDIA_OUT=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)
      if [ -n "$NVIDIA_OUT" ]; then
        GPU_VENDOR="nvidia"
        GPU_USABLE=true
        GPU_LAYERS=999
        info "GPU        : ${BOLD}NVIDIA — $NVIDIA_OUT${NC}"
        info "GPU layers : ${BOLD}999 (CUDA — offload all)${NC}"
      fi
    fi

    if [ "$GPU_VENDOR" = "none" ] && command -v rocm-smi > /dev/null 2>&1; then
      if rocm-smi > /dev/null 2>&1; then
        GPU_VENDOR="amd_rocm"
        GPU_USABLE=true
        GPU_LAYERS=999
        info "GPU        : ${BOLD}AMD GPU (ROCm detected)${NC}"
        info "GPU layers : ${BOLD}999 (ROCm — offload all)${NC}"
      fi
    fi

    if [ "$GPU_VENDOR" = "none" ] && command -v lspci > /dev/null 2>&1; then
      LSPCI_OUT=$(lspci 2>/dev/null | tr '[:upper:]' '[:lower:]')
      if echo "$LSPCI_OUT" | grep -q "intel.*arc"; then
        GPU_VENDOR="intel_arc"
        GPU_USABLE=true
        GPU_LAYERS=999
        info "GPU        : ${BOLD}Intel Arc (Vulkan/IPEX-LLM)${NC}"
      elif echo "$LSPCI_OUT" | grep -qE "amd|radeon"; then
        GPU_VENDOR="amd_vulkan"
        GPU_USABLE=true
        GPU_LAYERS=999
        info "GPU        : ${BOLD}AMD GPU (Vulkan — ROCm not available)${NC}"
      elif echo "$LSPCI_OUT" | grep -qE "intel.*(vga|display)"; then
        GPU_VENDOR="intel_igpu"
        GPU_USABLE=true
        GPU_LAYERS=999
        info "GPU        : ${BOLD}Intel iGPU (Vulkan — 4-6x speedup)${NC}"
      fi
    fi

    if [ "$GPU_VENDOR" = "none" ]; then
      warn "GPU        : None detected — CPU only"
    fi
  fi

  # ── Tier ──────────────────────────────────────────────────────────────────
  if   [ "$RAM_TOTAL_GB" -lt 2  ] 2>/dev/null; then TIER="micro"
  elif [ "$RAM_TOTAL_GB" -lt 4  ] 2>/dev/null; then TIER="low"
  elif [ "$RAM_TOTAL_GB" -lt 6  ] 2>/dev/null; then TIER="low_mid"
  elif [ "$RAM_TOTAL_GB" -lt 12 ] 2>/dev/null; then TIER="mid"
  elif [ "$RAM_TOTAL_GB" -lt 24 ] 2>/dev/null; then TIER="high"
  elif [ "$RAM_TOTAL_GB" -lt 64 ] 2>/dev/null; then TIER="desktop"
  else TIER="workstation"
  fi
  info "Tier       : ${BOLD}$TIER (${RAM_TOTAL_GB}GB RAM)${NC}"
}

check_existing() {
  if [ -f "$BIN_DIR/llama-cli" ] && [ -f "$LLAMDROP_DIR/llamdrop.py" ]; then
    warn "llamdrop is already installed."
    echo ""
    printf "  Reinstall? (y/N): "
    read choice
    if [ "$choice" != "y" ] && [ "$choice" != "Y" ]; then
      info "Run: llamdrop"
      exit 0
    fi
    rm -rf "$BIN_DIR"
  fi
}

install_packages() {
  step "Installing required packages"

  if [ "$PLATFORM" = "termux" ]; then
    info "Updating Termux packages..."
    pkg update -y 2>/dev/null || true
    for p in git cmake python clang libandroid-execinfo curl; do
      pkg install -y "$p" 2>/dev/null || true
    done
  elif [ "$PLATFORM" = "arch" ]; then
    sudo pacman -Sy --noconfirm git cmake python curl gcc 2>/dev/null || true
  elif [ "$PLATFORM" = "fedora" ]; then
    sudo dnf install -y git cmake python3 python3-pip curl gcc gcc-c++ 2>/dev/null || true
  else
    sudo apt update -q 2>/dev/null || true
    sudo apt install -y git cmake python3 python3-pip curl gcc g++ build-essential 2>/dev/null || true
  fi

  pip3 install rich --quiet 2>/dev/null || pip install rich --quiet 2>/dev/null || true
  success "Packages ready"
}

get_llama_binary() {
  step "Installing llama.cpp"
  info "No compilation needed!"
  echo ""

  mkdir -p "$BIN_DIR"

  # Method 1: Termux package manager (fastest, most reliable on Android)
  if [ "$PLATFORM" = "termux" ]; then
    info "Installing via Termux package manager..."
    pkg install -y llama-cpp llama-cpp-backend-vulkan 2>/dev/null
    LLAMA_BIN=$(which llama-cli 2>/dev/null || which llama-cpp 2>/dev/null)
    if [ -n "$LLAMA_BIN" ] && [ -f "$LLAMA_BIN" ]; then
      ln -sf "$LLAMA_BIN" "$BIN_DIR/llama-cli"
      chmod +x "$BIN_DIR/llama-cli"
      success "llama-cli ready via Termux package!"
      return 0
    fi
    warn "Termux package not available, trying direct download..."
  fi

  # Method 2: System package manager for Linux distros
  if [ "$PLATFORM" != "termux" ]; then
    info "Trying system package manager for llama-cli..."
    SYSTEM_BIN=$(which llama-cli 2>/dev/null)
    if [ -n "$SYSTEM_BIN" ] && [ -f "$SYSTEM_BIN" ]; then
      ln -sf "$SYSTEM_BIN" "$BIN_DIR/llama-cli"
      chmod +x "$BIN_DIR/llama-cli"
      success "llama-cli ready from system!"
      return 0
    fi
  fi

  # Method 3: Direct download from GitHub releases
  LLAMA_RELEASE="b8862"
  LLAMA_TAR="$HOME/.llamdrop/llama-bin.tar.gz"
  LLAMA_BIN_URL=""
  LLAMA_FALLBACK_URL=""

  if [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
    if [ "$PLATFORM" = "termux" ]; then
      LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-android-arm64.tar.gz"
    else
      # Linux ARM64 (Raspberry Pi 4/5, Orange Pi, etc.)
      LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-arm64.tar.gz"
    fi
  elif [ "$ARCH" = "x86_64" ] || [ "$ARCH" = "amd64" ]; then
    LLAMA_FALLBACK_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-x64.tar.gz"

    if [ "$GPU_VENDOR" = "nvidia" ]; then
      # llama.cpp does not publish ubuntu-cuda prebuilts; Vulkan accelerates modern NVIDIA on Linux
      info "Selecting Vulkan GPU build for NVIDIA GPU..."
      LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-vulkan-x64.tar.gz"
    elif [ "$GPU_VENDOR" = "amd_rocm" ]; then
      info "Selecting ROCm build for AMD GPU..."
      LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-rocm-7.2-x64.tar.gz"
    elif [ "$GPU_VENDOR" = "amd_vulkan" ] || [ "$GPU_VENDOR" = "intel_arc" ] || [ "$GPU_VENDOR" = "intel_igpu" ]; then
      info "Selecting Vulkan build for GPU acceleration..."
      LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-vulkan-x64.tar.gz"
    else
      # CPU-only build
      if [ "$CPU_HAS_AVX512" = "true" ]; then
        info "Selecting AVX-512 build..."
      elif [ "$CPU_HAS_AVX2" = "true" ]; then
        info "Selecting AVX2 build..."
      else
        info "Selecting generic CPU build..."
      fi
      LLAMA_BIN_URL="$LLAMA_FALLBACK_URL"
      LLAMA_FALLBACK_URL=""
    fi
  elif [ "$ARCH" = "armv7l" ] || [ "$ARCH" = "armv7" ]; then
    warn "32-bit ARM detected. Trying pkg install as fallback..."
    if [ "$PLATFORM" = "termux" ]; then
      pkg install -y llama-cpp llama-cpp-backend-vulkan 2>/dev/null
      LLAMA_BIN=$(which llama-cli 2>/dev/null)
      if [ -n "$LLAMA_BIN" ]; then
        ln -sf "$LLAMA_BIN" "$BIN_DIR/llama-cli"
        chmod +x "$BIN_DIR/llama-cli"
        success "llama-cli ready!"
        return 0
      fi
    fi
    error "No prebuilt binary for 32-bit ARM. Try: $(suggest_package_manager)"
    exit 1
  else
    warn "Unknown arch: $ARCH — attempting x86_64 binary as fallback"
    LLAMA_BIN_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_RELEASE}/llama-${LLAMA_RELEASE}-bin-ubuntu-x64.tar.gz"
  fi

  # Helper to download and unpack a candidate archive
  unpack_binary_tarball() {
    local target_url="$1"
    info "Downloading prebuilt binary for $ARCH (~60MB)..."
    rm -f "$LLAMA_TAR"
    if ! curl -fL --retry 3 --retry-delay 2 "$target_url" -o "$LLAMA_TAR" 2>/dev/null || [ ! -s "$LLAMA_TAR" ]; then
      rm -f "$LLAMA_TAR"
      return 1
    fi

    # Checksum verification if available
    local sha_url="${target_url}.sha256"
    local sha_file="${LLAMA_TAR}.sha256"
    info "Verifying checksum..."
    curl -sfL --retry 2 "$sha_url" -o "$sha_file" 2>/dev/null || true
    if [ -s "$sha_file" ]; then
      local expected_hash
      expected_hash=$(awk '{print $1}' "$sha_file" 2>/dev/null)
      if echo "$expected_hash" | grep -qE '^[0-9a-fA-F]{64}$'; then
        local actual_hash
        actual_hash=$(sha256sum "$LLAMA_TAR" 2>/dev/null | awk '{print $1}')
        if [ -n "$actual_hash" ] && [ "$expected_hash" != "$actual_hash" ]; then
          warn "SHA256 mismatch for archive. Corrupted download."
          rm -f "$LLAMA_TAR" "$sha_file"
          return 1
        fi
        info "Checksum OK."
      fi
      rm -f "$sha_file"
    else
      warn "Checksum file not available for this release — skipping verification."
    fi

    info "Extracting binary..."
    local extract_dir="$HOME/.llamdrop/llama_bin_extract"
    rm -rf "$extract_dir"
    mkdir -p "$extract_dir"
    if ! tar -xzf "$LLAMA_TAR" -C "$extract_dir" 2>/dev/null; then
      rm -rf "$extract_dir" "$LLAMA_TAR"
      return 1
    fi

    local found_bin
    found_bin=$(find "$extract_dir" -type f \( -name "llama-cli" -o -name "main" \) 2>/dev/null | head -1)
    if [ -n "$found_bin" ] && [ -f "$found_bin" ]; then
      cp "$found_bin" "$BIN_DIR/llama-cli"
      chmod +x "$BIN_DIR/llama-cli"
      # Copy shared libraries (.so, .so.0, .so.0.0.x) and preserve symlinks
      find "$extract_dir" -type f -name "*.so*" -exec cp {} "$BIN_DIR/" \; 2>/dev/null || true
      find "$extract_dir" -type l -name "*.so*" -exec cp -P {} "$BIN_DIR/" \; 2>/dev/null || true
      rm -rf "$extract_dir" "$LLAMA_TAR"
      return 0
    fi

    rm -rf "$extract_dir" "$LLAMA_TAR"
    return 1
  }

  if unpack_binary_tarball "$LLAMA_BIN_URL"; then
    success "llama-cli ready!"
    return 0
  fi

  # Attempt fallback if available
  if [ -n "$LLAMA_FALLBACK_URL" ]; then
    warn "Hardware-specific binary failed to download or unpack. Falling back to universal CPU build..."
    if unpack_binary_tarball "$LLAMA_FALLBACK_URL"; then
      success "llama-cli ready (CPU build)!"
      return 0
    fi
  fi

  error "Could not install llama-cli binary."
  error "Try manually: $(suggest_package_manager)"
  exit 1
}

resolve_release_tag() {
  if [ -n "${LLAMDROP_RELEASE_TAG:-}" ]; then
    echo "$LLAMDROP_RELEASE_TAG"
    return 0
  fi

  local resolved_url=""
  local tag=""

  if command -v curl >/dev/null 2>&1; then
    resolved_url=$(curl -fsSLI -o /dev/null -w '%{url_effective}' "$LLAMDROP_RELEASES_LATEST" 2>/dev/null || true)
    if echo "$resolved_url" | grep -q '/releases/tag/'; then
      tag=$(echo "$resolved_url" | sed 's|.*/releases/tag/||; s|[?#].*||; s|/*$||')
    fi
  fi

  if [ -z "$tag" ] && command -v wget >/dev/null 2>&1; then
    resolved_url=$(wget --spider -S --max-redirect=5 "$LLAMDROP_RELEASES_LATEST" 2>&1 | grep -iE '^[[:space:]]*location:' | tail -n 1 | awk '{print $2}' | tr -d '\r' || true)
    if echo "$resolved_url" | grep -q '/releases/tag/'; then
      tag=$(echo "$resolved_url" | sed 's|.*/releases/tag/||; s|[?#].*||; s|/*$||')
    fi
  fi

  if echo "$tag" | grep -qE '^[A-Za-z0-9][A-Za-z0-9._-]*$' && [ "$tag" != "latest" ] && [ "$tag" != "main" ] && [ "$tag" != "master" ]; then
    echo "$tag"
  else
    echo "$LLAMDROP_FALLBACK_TAG"
  fi
}

install_llamdrop() {
  step "Installing llamdrop"

  mkdir -p "$LLAMDROP_DIR/modules"
  mkdir -p "$LLAMDROP_DIR/models"
  mkdir -p "$LLAMDROP_DIR/sessions"

  info "Installing llamdrop scripts..."

  SCRIPT_SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"

  if [ -f "$SCRIPT_SOURCE_DIR/llamdrop.py" ] && [ "$SCRIPT_SOURCE_DIR" != "$LLAMDROP_DIR" ]; then
    cp "$SCRIPT_SOURCE_DIR/llamdrop.py" "$LLAMDROP_DIR/"
    cp "$SCRIPT_SOURCE_DIR/models.json" "$LLAMDROP_DIR/"
    cp -r "$SCRIPT_SOURCE_DIR/modules/"* "$LLAMDROP_DIR/modules/" 2>/dev/null || true
  else
    RELEASE_TAG=$(resolve_release_tag)
    LLAMDROP_RAW="https://raw.githubusercontent.com/DeVenLucaz/llamdrop/${RELEASE_TAG}"
    info "Downloading release ${BOLD}${RELEASE_TAG}${NC}..."

    for file in llamdrop.py models.json; do
      curl -fsSL "$LLAMDROP_RAW/$file" -o "$LLAMDROP_DIR/$file" 2>/dev/null || \
      wget -q "$LLAMDROP_RAW/$file" -O "$LLAMDROP_DIR/$file" 2>/dev/null || true
    done

    if [ ! -s "$LLAMDROP_DIR/llamdrop.py" ]; then
      error "Failed to download llamdrop.py for release ${RELEASE_TAG}."
      exit 1
    fi

    for module in __init__.py logger.py device.py browser.py downloader.py \
                  download_transport.py launcher.py chat.py chat_ui.py \
                  prompts.py inference.py hf_search.py ram_monitor.py \
                  updater.py i18n.py benchmarks.py doctor.py doctor_checks.py \
                  filecontext.py config.py battery.py prober.py specs.py \
                  specs_types.py specs_format.py hw_detect.py tui_menu.py \
                  validation.py views.py; do
      curl -fsSL "$LLAMDROP_RAW/modules/$module" \
        -o "$LLAMDROP_DIR/modules/$module" 2>/dev/null || \
      wget -q "$LLAMDROP_RAW/modules/$module" \
        -O "$LLAMDROP_DIR/modules/$module" 2>/dev/null || true
    done

    mkdir -p "$LLAMDROP_DIR/modules/backends"
    for backend in __init__.py ollama.py; do
      curl -fsSL "$LLAMDROP_RAW/modules/backends/$backend" \
        -o "$LLAMDROP_DIR/modules/backends/$backend" 2>/dev/null || \
      wget -q "$LLAMDROP_RAW/modules/backends/$backend" \
        -O "$LLAMDROP_DIR/modules/backends/$backend" 2>/dev/null || true
    done
  fi

  # Capture the llama.cpp release tag actually used
  LLAMA_COMMIT="${LLAMA_RELEASE:-unknown}"

  cat > "$LLAMDROP_DIR/config.json" << EOF
{
  "bin_dir": "$BIN_DIR",
  "models_dir": "$LLAMDROP_DIR/models",
  "sessions_dir": "$LLAMDROP_DIR/sessions",
  "platform": "$PLATFORM",
  "arch": "$ARCH",
  "llama_commit": "$LLAMA_COMMIT",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

  if [ "$PLATFORM" = "termux" ]; then
    LAUNCHER="$PREFIX/bin/llamdrop"
    mkdir -p "$PREFIX/bin"
    printf '#!%s/bin/bash\npython3 %s/llamdrop.py "$@"\n' "${PREFIX:-/data/data/com.termux/files/usr}" "$LLAMDROP_DIR" > "$LAUNCHER"
    if command -v termux-fix-shebang >/dev/null 2>&1; then
      termux-fix-shebang "$LAUNCHER" 2>/dev/null || true
    fi
  else
    LAUNCHER="$HOME/.local/bin/llamdrop"
    mkdir -p "$HOME/.local/bin"
    printf '#!/usr/bin/env bash\npython3 %s/llamdrop.py "$@"\n' "$LLAMDROP_DIR" > "$LAUNCHER"
  fi
  chmod +x "$LAUNCHER"
  success "llamdrop installed"

  # Configure PATH for non-Termux systems
  if [ "$PLATFORM" != "termux" ]; then
    if [ -w "/usr/local/bin" ]; then
      ln -sf "$LAUNCHER" "/usr/local/bin/llamdrop" 2>/dev/null || true
    fi

    # Configure fish user paths if fish is installed
    if command -v fish >/dev/null 2>&1; then
      fish -c "fish_add_path -U $HOME/.local/bin" 2>/dev/null || true
      if [ -d "$HOME/.config/fish" ]; then
        mkdir -p "$HOME/.config/fish"
        if [ -f "$HOME/.config/fish/config.fish" ]; then
          if ! grep -q '\.local/bin' "$HOME/.config/fish/config.fish"; then
            echo 'fish_add_path -a $HOME/.local/bin' >> "$HOME/.config/fish/config.fish"
          fi
        else
          echo 'fish_add_path -a $HOME/.local/bin' > "$HOME/.config/fish/config.fish"
        fi
      fi
    fi

    # Configure bash
    if [ -f "$HOME/.bashrc" ] && ! grep -q '\.local/bin' "$HOME/.bashrc"; then
      echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    fi

    # Configure zsh
    if [ -f "$HOME/.zshrc" ] && ! grep -q '\.local/bin' "$HOME/.zshrc"; then
      echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.zshrc"
    fi
  fi
}

finish() {
  echo ""
  echo "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo ""
  success "llamdrop is installed and ready!"
  echo ""

  # ── Device Profile + model recommendations (specs.py) ───────────────────
  step "Your device profile"
  if command -v python3 > /dev/null 2>&1; then
    SPECS_PY="$LLAMDROP_DIR/modules/specs.py"
    if [ -f "$SPECS_PY" ]; then
      python3 "$SPECS_PY" 2>/dev/null || true
    else
      # Fallback: print what we detected in bash
      echo ""
      info "Platform  : $PLATFORM"
      info "Arch      : $ARCH"
      info "RAM       : ${RAM_TOTAL_GB}GB"
      info "Tier      : $TIER"
      info "GPU       : $GPU_VENDOR (layers: $GPU_LAYERS)"
      echo ""
      info "Tip: run 'python3 $SPECS_PY' for full device analysis"
    fi
  fi

  echo ""
  echo "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo ""
  echo -e "  ${BOLD}Start it by typing:${NC}"
  echo ""
  echo -e "    ${GREEN}${BOLD}llamdrop${NC}"
  echo ""

  # Notice for shells where ~/.local/bin might not yet be in active PATH
  if [ "$PLATFORM" != "termux" ]; then
    case ":$PATH:" in
      *":$HOME/.local/bin:"*|*":/usr/local/bin:"*) ;;
      *)
        echo -e "  ${YELLOW}${BOLD}Note on PATH:${NC} If typing 'llamdrop' returns unknown command,"
        if [ -n "$FISH_VERSION" ] || echo "$SHELL" | grep -q "fish" || command -v fish >/dev/null 2>&1; then
          echo -e "  run: ${CYAN}fish_add_path ~/.local/bin${NC} (or restart your terminal)"
        else
          echo -e "  run: ${CYAN}export PATH=\"\$HOME/.local/bin:\$PATH\"${NC} (or restart your terminal)"
        fi
        echo ""
        ;;
    esac
  fi

  echo "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo ""
}

banner
detect_platform
detect_hardware
check_existing
install_packages
get_llama_binary
install_llamdrop
finish

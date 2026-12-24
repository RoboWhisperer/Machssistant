#!/usr/bin/env bash
# Install Mach on a Raspberry Pi 5 (Raspberry Pi OS Bookworm 64-bit).
#
#   bash scripts/install.sh
#
# Safe to run twice: it skips work that is already done.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${HOME}"
MACH_DIR="${HOME_DIR}/mach"
MODELS="${MACH_DIR}/models"
VENV="${ROOT}/.venv"
VOSK_MODEL="vosk-model-small-en-us-0.15"
VOICE="en_US-lessac-medium"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1 ($2)"; exit 1; }; }

say "Mach install — ${ROOT}"

if [ "$(uname -m)" != "aarch64" ]; then
  echo "warning: this is $(uname -m), not aarch64. Mach will run, but the models are tuned for a Pi."
fi

say "1/8 system packages"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
  python3-venv python3-pip alsa-utils git curl unzip libportaudio2 chromium cage tmux

say "2/8 Python environment"
if [ ! -d "${VENV}" ]; then python3 -m venv "${VENV}"; fi
"${VENV}/bin/pip" install --quiet --upgrade pip
"${VENV}/bin/pip" install --quiet -e "${ROOT}[audio]"
# The mach command, in a folder every shell has on PATH.
mkdir -p "${HOME_DIR}/.local/bin"
cat > "${HOME_DIR}/.local/bin/mach" <<EOF
#!/bin/sh
# Add Freebuff and Node.js to PATH so "mach ask" works in any shell, also over SSH.
PATH="${HOME_DIR}/.local/bin:${HOME_DIR}/.local/node/bin:\$PATH"
export PATH
exec "${VENV}/bin/mach" --config "${ROOT}/config.toml" "\$@"
EOF
chmod +x "${HOME_DIR}/.local/bin/mach"
echo "command: ${HOME_DIR}/.local/bin/mach"

say "3/8 Freebuff CLI (Node.js in your home folder, no root)"
export PATH="${HOME_DIR}/.local/bin:${HOME_DIR}/.local/node/bin:${PATH}"
if ! command -v freebuff >/dev/null 2>&1; then
  if [ ! -x "${HOME_DIR}/.local/node/bin/node" ]; then
    NODE_VERSION="v26.15.1"
    case "$(uname -m)" in
      aarch64) NODE_ARCH=arm64 ;;
      x86_64) NODE_ARCH=x64 ;;
      *) echo "no Node.js download for $(uname -m); install Node.js and freebuff by hand"; exit 1 ;;
    esac
    mkdir -p "${HOME_DIR}/.local/node"
    curl -fL --progress-bar -o /tmp/node.tar.xz \
      "https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-${NODE_ARCH}.tar.xz"
    tar -xJf /tmp/node.tar.xz -C "${HOME_DIR}/.local/node" --strip-components=1
    rm -f /tmp/node.tar.xz
  fi
  ln -sf "${HOME_DIR}/.local/node/bin/node" "${HOME_DIR}/.local/bin/node"
  "${HOME_DIR}/.local/node/bin/npm" install -g freebuff@latest --prefix "${HOME_DIR}/.local"
fi
ln -sf "${HOME_DIR}/.local/node/bin/node" "${HOME_DIR}/.local/bin/node"
echo "freebuff: $("${HOME_DIR}/.local/bin/freebuff" -v 2>/dev/null || echo 'on PATH')"

say "4/8 folders"
# An SSH command without a terminal (ssh pi 'mach ...') does not read ~/.profile.
# Link the commands into /usr/local/bin so they work from every shell.
link_path() {
  local src="$1" dst="/usr/local/bin/$2"
  if [ -w /usr/local/bin ]; then
    ln -sf "${src}" "${dst}"
  elif [ -t 0 ]; then
    sudo ln -sf "${src}" "${dst}"
  else
    echo "run this once so non-login SSH finds $2: sudo ln -sf ${src} ${dst}"
  fi
}
# freebuff starts with "#!/usr/bin/env node", so node must be on PATH too.
link_path "${HOME_DIR}/.local/bin/mach" mach
link_path "${HOME_DIR}/.local/bin/freebuff" freebuff
link_path "${HOME_DIR}/.local/node/bin/node" node

mkdir -p "${MODELS}" "${MACH_DIR}/workspace"
if [ ! -d "${MACH_DIR}/workspace/.git" ]; then
  git -C "${MACH_DIR}/workspace" init -q
fi

say "5/8 speech models (about 100 MB, once)"
if [ ! -d "${MODELS}/${VOSK_MODEL}" ]; then
  curl -fL --progress-bar -o /tmp/vosk.zip "https://alphacephei.com/vosk/models/${VOSK_MODEL}.zip"
  unzip -q -o /tmp/vosk.zip -d "${MODELS}"
  rm -f /tmp/vosk.zip
fi
if [ ! -f "${MODELS}/${VOICE}.onnx" ]; then
  base="https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
  curl -fL --progress-bar -o "${MODELS}/${VOICE}.onnx" "${base}/${VOICE}.onnx"
  curl -fL --progress-bar -o "${MODELS}/${VOICE}.onnx.json" "${base}/${VOICE}.onnx.json"
fi

say "6/8 config"
if [ ! -f "${ROOT}/config.toml" ]; then
  cp "${ROOT}/config.example.toml" "${ROOT}/config.toml"
  sed -i "s|~/mach/models|${MODELS}|g; s|~/mach/workspace|${MACH_DIR}/workspace|g" "${ROOT}/config.toml"
  echo "wrote ${ROOT}/config.toml"
fi

# Keep the desktop keyring dialog off the screen. The Freebuff CLI asks the
# keyring for the login token at start, then uses its credentials file. With no
# secrets service the ask fails at once, and no dialog pops up on the panel.
mkdir -p "${HOME_DIR}/.local/share/dbus-1/services"
cat > "${HOME_DIR}/.local/share/dbus-1/services/org.freedesktop.secrets.service" <<'EOF'
[D-BUS Service]
Name=org.freedesktop.secrets
Exec=/bin/false
EOF
systemctl --user mask --now gnome-keyring-daemon.socket gnome-keyring-daemon.service 2>/dev/null || true
pkill -f 'gnome-keyring-daemon --start' 2>/dev/null || true
echo "keyring dialog off: the login token stays in the Freebuff credentials file"

say "7/8 swap (a long Freebuff run must not starve the screen)"
if [ -f /etc/dphys-swapfile ]; then
  conf=/etc/dphys-swapfile
  if grep -q '^CONF_SWAPSIZE=100$' "${conf}" 2>/dev/null; then
    sudo sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=2048/' "${conf}"
    sudo dphys-swapfile setup && sudo dphys-swapfile swapon
    echo "swap raised to 2 GB"
  else
    echo "swap already configured, left alone"
  fi
else
  echo "no dphys-swapfile; check swap by hand with: free -m"
fi

say "8/8 services and autostart"
bash "${ROOT}/scripts/autostart.sh" on

cat <<EOF

Mach is installed.

Three things only you can do:

  1. Sign the Freebuff CLI in (it needs an account):
       freebuff login

  2. Turn the panel to portrait, then log out and back in:
       bash ${ROOT}/scripts/rotate.sh

  3. Check the parts:
       bash ${ROOT}/scripts/selftest.sh

For a full setup in one step, run:  bash ${ROOT}/scripts/setup.sh
Control:  bash ${ROOT}/scripts/mach.sh start | stop | restart | status | logs
Remove:   bash ${ROOT}/scripts/uninstall.sh

Logs:  journalctl --user -u mach -f
Panel: http://127.0.0.1:8765
Command: mach ask "what is 12 times 9"
EOF

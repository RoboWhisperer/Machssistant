#!/usr/bin/env bash
# Remove Mach from this device.
#
#   bash scripts/uninstall.sh           stop the services, remove the services, the Python
#                                       environment, the speech models and the kiosk profile
#   bash scripts/uninstall.sh --purge   also delete config.toml, ~/mach (workspace and models)
#                                       and the token in ~/.config/mach
#
# Nothing here touches the project source folder, except config.toml with --purge.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MACH_DIR="${HOME}/mach"
PURGE=0
ASSUME_YES=0
for arg in "$@"; do
  case "${arg}" in
    --purge) PURGE=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    *) echo "use: bash scripts/uninstall.sh [--purge] [--yes]" >&2; exit 2 ;;
  esac
done

say() { printf '\n%s\n' "$*"; }

if [ "${PURGE}" = 1 ] && [ "${ASSUME_YES}" = 0 ]; then
  if [ -t 0 ]; then
    printf 'Also delete config.toml, the workspace in %s and the access token? [y/N] ' "${MACH_DIR}"
    read -r answer
    case "${answer}" in
      y|Y|yes|YES) ASSUME_YES=1 ;;
      *) echo "stopped: nothing was removed" >&2; exit 1 ;;
    esac
  else
    echo "refusing --purge without a terminal: add --yes to confirm" >&2
    exit 1
  fi
fi

say "1/5 stop and disable services"
systemctl --user disable --now mach-kiosk.service mach.service 2>/dev/null || true
rm -f "${HOME}/.config/systemd/user/mach.service" \
      "${HOME}/.config/systemd/user/mach-kiosk.service" \
      "${HOME}/.config/autostart/mach-rotate.desktop" \
      "${HOME}/.local/share/dbus-1/services/org.freedesktop.secrets.service"
systemctl --user unmask gnome-keyring-daemon.socket gnome-keyring-daemon.service 2>/dev/null || true
systemctl --user daemon-reload 2>/dev/null || true
echo "services removed"

say "2/5 Python environment"
rm -rf "${ROOT}/.venv"
rm -f "${HOME}/.local/bin/mach"
for name in mach freebuff node; do
  if [ -L "/usr/local/bin/${name}" ]; then sudo rm -f "/usr/local/bin/${name}"; fi
done
echo "removed ${ROOT}/.venv and the mach command"

say "3/5 speech models and kiosk profile"
rm -rf "${MACH_DIR}/models" "${MACH_DIR}/kiosk.sh" "${HOME}/.config/mach/chromium"
echo "removed the models and the Chromium profile"

if [ "${PURGE}" = 1 ]; then
  say "4/5 config, workspace and token"
  rm -f "${ROOT}/config.toml"
  rm -rf "${MACH_DIR}" "${HOME}/.config/mach"
  echo "removed ${ROOT}/config.toml, ${MACH_DIR} and ${HOME}/.config/mach"
else
  say "4/5 kept"
  echo "kept: ${ROOT}/config.toml, ${MACH_DIR} and ${HOME}/.config/mach"
  echo "run with --purge to delete them too"
fi

say "5/5 system packages"
echo "Left in place on purpose: system packages (apt) and swap in /etc/dphys-swapfile."
echo "Remove the packages by hand only if nothing else uses them:"
echo "  sudo apt-get remove python3-venv python3-pip alsa-utils git curl unzip libportaudio2 chromium cage tmux"
echo "  sudo apt-get autoremove"

say "Mach is uninstalled."

#!/usr/bin/env bash
# Start Mach at every login: the daemon and the full-screen panel.
#
#   bash scripts/autostart.sh on       start now, and again at every login
#   bash scripts/autostart.sh off      stop now, and stay off at login
#   bash scripts/autostart.sh status   show if each service is enabled and running
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="${HOME}/.config/systemd/user"
UNITS=(mach.service mach-kiosk.service)
ACTION="${1:-status}"

need_user_systemd() {
  if ! systemctl --user show-environment >/dev/null 2>&1; then
    echo "No systemd user session for $(id -un)." >&2
    echo "Run this as the desktop user, not as root and not over a plain SSH shell." >&2
    exit 1
  fi
}

write_units() {
  mkdir -p "${UNIT_DIR}"
  for unit in "${UNITS[@]}"; do
    src="${ROOT}/systemd/${unit}"
    if [ ! -f "${src}" ]; then
      echo "missing: ${src}" >&2
      exit 1
    fi
    sed "s|__ROOT__|${ROOT}|g" "${src}" > "${UNIT_DIR}/${unit}"
  done
}

case "${ACTION}" in
  on)
    need_user_systemd
    write_units
    # Older copies of mach-kiosk.service were wanted by graphical-session.target,
    # which the Pi desktop never starts. Drop that link so the panel starts at login.
    rm -f "${UNIT_DIR}/graphical-session.target.wants/mach-kiosk.service"
    systemctl --user daemon-reload
    systemctl --user enable --now "${UNITS[@]}"
    echo "autostart on: Mach and the panel start at every login"
    ;;
  off)
    need_user_systemd
    systemctl --user disable --now "${UNITS[@]}" 2>/dev/null || true
    systemctl --user daemon-reload 2>/dev/null || true
    echo "autostart off: Mach does not start at login"
    ;;
  status)
    for unit in "${UNITS[@]}"; do
      enabled="$(systemctl --user is-enabled "${unit}" 2>/dev/null || true)"
      active="$(systemctl --user is-active "${unit}" 2>/dev/null || true)"
      printf '%-20s %-10s %s\n' "${unit}" "${enabled:-missing}" "${active:-inactive}"
    done
    ;;
  *)
    echo "use: bash scripts/autostart.sh on | off | status" >&2
    exit 2
    ;;
esac

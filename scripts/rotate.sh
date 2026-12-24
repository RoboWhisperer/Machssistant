#!/usr/bin/env bash
# Put the 7" panel in portrait.
#
# Raspberry Pi OS Bookworm runs a Wayland session (labwc or wayfire). Rotation belongs to the
# compositor, so this sets it for the current session and writes it into the session's
# autostart so it survives a reboot.
set -euo pipefail

TRANSFORM="${1:-90}"
AUTOSTART="${HOME}/.config/autostart/mach-rotate.desktop"

if command -v wlr-randr >/dev/null 2>&1; then
  OUTPUT="$(wlr-randr --json 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["name"])' 2>/dev/null || true)"
  OUTPUT="${OUTPUT:-HDMI-A-1}"
  wlr-randr --output "${OUTPUT}" --transform "${TRANSFORM}"
  mkdir -p "$(dirname "${AUTOSTART}")"
  cat > "${AUTOSTART}" <<EOF
[Desktop Entry]
Type=Application
Name=Mach panel rotation
Exec=wlr-randr --output ${OUTPUT} --transform ${TRANSFORM}
X-GNOME-Autostart-enabled=true
EOF
  echo "rotated ${OUTPUT} to ${TRANSFORM} degrees, and again at every login"
  exit 0
fi

if command -v xrandr >/dev/null 2>&1; then
  xrandr --output "$(xrandr | awk '/ connected/{print $1; exit}')" --rotate left
  echo "rotated with xrandr (X11 session)"
  exit 0
fi

cat <<'EOF'
No compositor tool found.

Draw the panel in portrait one of these ways instead:

  Raspberry Pi OS Bookworm (Wayland):
      sudo apt install wlr-randr
      bash scripts/rotate.sh 90

  X11:
      sudo apt install xrandr
      bash scripts/rotate.sh 90

  Kernel level, before the desktop starts (works with any session):
      sudo nano /boot/firmware/cmdline.txt
      add:  video=HDMI-A-1:480x800M@60,rotate=90
      sudo reboot
EOF
exit 1

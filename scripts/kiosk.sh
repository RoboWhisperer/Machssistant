#!/usr/bin/env bash
# Show the Mach panel full screen and keep it there.
set -u

URL="${MACH_URL:-http://127.0.0.1:8765/}"

# The daemon needs a moment on a cold boot.
for _ in $(seq 1 60); do
  if curl -fsS --max-time 1 "${URL}healthz" >/dev/null 2>&1; then break; fi
  sleep 1
done

BROWSER="$(command -v chromium || command -v chromium-browser)"
if [ -z "${BROWSER}" ]; then
  echo "kiosk: chromium is not installed" >&2
  exit 1
fi

# On a cold boot the desktop may start after this service. Wait for its display.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
for _ in $(seq 1 60); do
  if [ -S "${XDG_RUNTIME_DIR}/${WAYLAND_DISPLAY}" ]; then break; fi
  sleep 1
done

PROFILE="${HOME}/.config/mach/chromium"
mkdir -p "${PROFILE}"

exec "${BROWSER}" \
  --kiosk \
  --app="${URL}" \
  --user-data-dir="${PROFILE}" \
  --window-size=480,800 \
  --window-position=0,0 \
  --noerrdialogs \
  --disable-infobars \
  --disable-session-crashed-bubble \
  --disable-features=Translate,MediaRouter \
  --overscroll-history-navigation=0 \
  --password-store=basic \
  --autoplay-policy=no-user-gesture-required \
  2>/dev/null

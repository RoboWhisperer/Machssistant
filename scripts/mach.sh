#!/usr/bin/env bash
# Control the Mach services.
#
#   bash scripts/mach.sh start      start the daemon and the panel now
#   bash scripts/mach.sh stop       stop both
#   bash scripts/mach.sh restart    restart both
#   bash scripts/mach.sh status     show what both services are doing
#   bash scripts/mach.sh logs       follow the daemon log
set -euo pipefail

UNITS=(mach.service mach-kiosk.service)
ACTION="${1:-status}"

if ! systemctl --user show-environment >/dev/null 2>&1; then
  echo "No systemd user session for $(id -un)." >&2
  echo "Run this as the desktop user, not as root and not over a plain SSH shell." >&2
  exit 1
fi

case "${ACTION}" in
  start)   systemctl --user start "${UNITS[@]}" ;;
  stop)    systemctl --user stop mach-kiosk.service mach.service ;;
  restart) systemctl --user restart "${UNITS[@]}" ;;
  status)  systemctl --user status --no-pager "${UNITS[@]}" || true ;;
  logs)    exec journalctl --user -u mach.service -f ;;
  *)
    echo "use: bash scripts/mach.sh start | stop | restart | status | logs" >&2
    exit 2
    ;;
esac

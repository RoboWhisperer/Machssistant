#!/usr/bin/env bash
# One command first-time setup on a Raspberry Pi.
#
#   bash scripts/setup.sh
#
# Runs the install, turns on autostart, turns the panel to portrait and checks the hardware.
# Safe to run twice.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

bash "${ROOT}/scripts/install.sh"

printf '\n== panel rotation ==\n'
if ! bash "${ROOT}/scripts/rotate.sh" 90; then
  echo "rotation skipped: run it again after you log in to the desktop"
fi

printf '\n== selftest ==\n'
bash "${ROOT}/scripts/selftest.sh" || echo "the selftest found problems; read the lines above"

cat <<EOF

Setup is done.

Still yours to do, because it needs your account or your ears:

  1. Sign the Freebuff CLI in:   freebuff login
  2. Listen to the speaker and talk to the microphone:  bash ${ROOT}/scripts/selftest.sh

Start and stop:   bash ${ROOT}/scripts/mach.sh start | stop | restart | status | logs
Autostart:        bash ${ROOT}/scripts/autostart.sh on | off | status
Remove Mach:      bash ${ROOT}/scripts/uninstall.sh
EOF

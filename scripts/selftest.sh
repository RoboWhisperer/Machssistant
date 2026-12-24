#!/usr/bin/env bash
# Check the hardware and every part Mach needs, then play a test tone and record a phrase.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${ROOT}/.venv"
MACH="${VENV}/bin/mach"

echo "== Mach selftest =="
if [ ! -x "${MACH}" ]; then
  echo "not installed yet: run bash scripts/install.sh"
  exit 1
fi

"${MACH}" selftest

echo
echo "== speaker =="
if command -v speaker-test >/dev/null 2>&1; then
  timeout 4 speaker-test -t sine -f 440 -l 1 >/dev/null 2>&1 && echo "tone played" || echo "tone failed (check the speaker)"
else
  echo "speaker-test not installed (alsa-utils)"
fi

echo
echo "== microphone: say five words, recording for 4 seconds =="
TMP="$(mktemp -d)"
if arecord -q -d 4 -f S16_LE -r 16000 -c 1 "${TMP}/mic.wav" 2>/dev/null; then
  echo "recorded ${TMP}/mic.wav"
  "${MACH}" transcribe "${TMP}/mic.wav"
else
  echo "recording failed: check the USB microphone"
fi

echo
echo "== panel =="
curl -fsS --max-time 2 http://127.0.0.1:8765/healthz && echo || echo "the daemon is not answering on 127.0.0.1:8765"
rm -rf "${TMP}"

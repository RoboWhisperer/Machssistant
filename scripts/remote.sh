#!/usr/bin/env bash
# Let one other computer watch and control Mach over Tailscale.
#
#   bash scripts/remote.sh          # on the Pi, in this folder
#
# Tailscale is a private network between your own devices: no ports on the router, and
# only machines in your tailnet can knock. The script installs it, joins the tailnet,
# turns on Tailscale SSH for your Pi user, makes the panel token, binds the panel to the
# tailnet, and turns on the Pi's VNC server, pinned to the tailnet address. It prints the
# four addresses at the end.
#
# Safe to run twice: it skips work that is already done.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${ROOT}/config.toml"
TOKEN_FILE="${XDG_CONFIG_HOME:-${HOME}/.config}/mach/token"
# The Pi's VNC package reads this. Override it only to try the script on another machine.
WAYVNC_CONFIG="${WAYVNC_CONFIG:-/etc/wayvnc/config}"
WAYVNC_DROPIN="${WAYVNC_DROPIN:-/etc/systemd/system/wayvnc.service.d/tailnet.conf}"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }

say "1/4 Tailscale and tmux"
if ! have tailscale; then
  curl -fsSL https://tailscale.com/install.sh | sh
else
  echo "Tailscale is already installed"
fi
if ! have tmux; then
  sudo apt-get update -qq && sudo apt-get install -y --no-install-recommends tmux \
    || echo "could not install tmux; the panel and SSH still work, the terminal does not" >&2
else
  echo "tmux is already installed"
fi

state="$(tailscale status --json 2>/dev/null \
  | python3 -c 'import json,sys;print(json.load(sys.stdin).get("BackendState",""))' 2>/dev/null || true)"

if [ "${state}" != "Running" ]; then
  echo "Tailscale needs you to sign in. Open the URL it prints for you."
  sudo tailscale up --ssh --operator="${USER}"
else
  # SSH over the tailnet, and no sudo for everyday tailscale commands.
  sudo tailscale set --ssh
  sudo tailscale set --operator="${USER}"
fi

IP="$(tailscale ip -4 2>/dev/null | head -n1 || true)"
NAME="$(tailscale status --json 2>/dev/null \
  | python3 -c 'import json,sys;print((json.load(sys.stdin).get("Self",{}).get("DNSName") or "").rstrip("."))' 2>/dev/null || true)"

if [ -z "${IP}" ]; then
  echo "Not connected to the tailnet yet. Run this script again after the sign-in." >&2
  exit 1
fi

say "2/4 Panel token"
mkdir -p "$(dirname "${TOKEN_FILE}")"
if [ -s "${TOKEN_FILE}" ]; then
  echo "token already in ${TOKEN_FILE}"
  chmod 600 "${TOKEN_FILE}"
else
  ( umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "${TOKEN_FILE}" )
  echo "wrote ${TOKEN_FILE}"
fi
TOKEN="$(cat "${TOKEN_FILE}")"

say "3/4 Panel on the tailnet"
BOUND=1
if [ -f "${CONF}" ]; then
  # Match the line however it is written: any spacing, or no quotes.
  sed -i -E 's#^[[:space:]]*host[[:space:]]*=[[:space:]]*.*(127\.0\.0\.1|localhost|::1).*$#host = "0.0.0.0"#' "${CONF}"
  if grep -qE '^host = "0\.0\.0\.0"$' "${CONF}"; then
    echo "config.toml: host = 0.0.0.0"
  elif grep -qE '^[[:space:]]*host[[:space:]]*=' "${CONF}"; then
    BOUND=0
    echo "config.toml sets another host, so the panel stays there. Set host = \"0.0.0.0\" in" \
      "${CONF} and restart Mach, or this script prints a link that cannot work yet." >&2
  else
    BOUND=0
    echo "config.toml has no host line in [server]. Add host = \"0.0.0.0\" there and" \
      "restart Mach, or this script prints a link that cannot work yet." >&2
  fi
else
  BOUND=0
  echo "no ${CONF}: run scripts/install.sh first" >&2
fi
systemctl --user restart mach.service 2>/dev/null \
  || echo "mach is not a user service here; start it by hand: .venv/bin/mach daemon"

say "4/4 Remote desktop, tailnet only"
if ! have wayvnc; then
  sudo apt-get update -qq && sudo apt-get install -y --no-install-recommends wayvnc \
    || echo "could not install wayvnc; the panel and SSH still work" >&2
fi
if have raspi-config; then
  sudo raspi-config nonint do_vnc 0 >/dev/null 2>&1 \
    || echo "could not switch VNC on in raspi-config; Interface Options, VNC" >&2
fi

if [ -f "${WAYVNC_CONFIG}" ]; then
  # The Pi's package ships address=:: which answers on every network. Pin it to the tailnet.
  if grep -q '^address=' "${WAYVNC_CONFIG}"; then
    sudo sed -i "s|^address=.*|address=${IP}|" "${WAYVNC_CONFIG}"
  else
    printf 'address=%s\n' "${IP}" | sudo tee -a "${WAYVNC_CONFIG}" >/dev/null
  fi
  echo "${WAYVNC_CONFIG}: address=${IP} (the tailnet address only)"
else
  echo "no ${WAYVNC_CONFIG}: VNC is not set up, so there is no desktop to share" >&2
fi

# On a cold boot wayvnc starts before the tailnet address exists, and cannot bind to it.
sudo install -d -m 0755 "$(dirname "${WAYVNC_DROPIN}")"
printf '[Unit]\nAfter=tailscaled.service\nWants=tailscaled.service\n' \
  | sudo tee "${WAYVNC_DROPIN}" >/dev/null
sudo systemctl daemon-reload
if sudo systemctl restart wayvnc 2>/dev/null; then
  if have ss && ss -tln 2>/dev/null | grep -q "${IP}:5900"; then
    echo "wayvnc listens on ${IP}:5900 and nowhere else"
  else
    echo "wayvnc restarted; check the address with: ss -tln | grep 5900"
  fi
else
  echo "wayvnc did not restart; check: systemctl status wayvnc" >&2
fi

WHO="${NAME:-${IP}}"
if [ "${BOUND}" -eq 1 ]; then
  PANEL="http://${WHO}:8765/?k=${TOKEN}"
else
  PANEL="not on the tailnet yet: set host = 0.0.0.0 in config.toml (see the note above)"
fi
cat <<EOF

Mach is reachable from your tailnet:

  panel    ${PANEL}
  terminal ssh -t ${USER}@${WHO} tmux attach -t mach
  shell    ssh ${USER}@${WHO}
  screen   vnc://${WHO}:5900   (the Pi desktop, user ${USER})

The terminal command puts you in the same tmux session Mach types into: the real Freebuff
screen, every command as it runs, and you can type into it. Leave it with Ctrl-B then D;
the session keeps running.

Notes
  - The token is the key to the panel. Anyone who has it can ask questions and stop runs.
  - VNC listens on ${IP} only, so it is reachable over the tailnet and nowhere else.
    If the Tailscale address ever changes, run this script again to repin it.
  - To close remote access again: delete ${TOKEN_FILE}, set host = "127.0.0.1" in
    config.toml, and set address=:: back in ${WAYVNC_CONFIG}. Then restart both.
EOF

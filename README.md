# Mach

A voice assistant appliance for a Raspberry Pi 5 with a 7" touchscreen, in portrait.

Say **"Mach"**, ask a question, and Mach sends it to the Freebuff CLI on the same device,
reads back what Freebuff found, and says it out loud. The screen shows the question, every
tool Freebuff used, and the answer.

Wake word, speech-to-text and speech synthesis all run on the Pi. Nothing about your voice
leaves the device. The one network call is the Freebuff CLI itself.

```
You:   "Mach, what is using the most memory?"
Mach:  { need|work|answer }  →  "Python is using 412 megabytes, mostly the Vosk model."
```

## What is in the box

| Part | What it does | Runs on |
|---|---|---|
| `mach/wake/listener.py` | Wake word "Mach" and question capture | Vosk, offline |
| `mach/brain/bridge.py` | Types the question into the Freebuff CLI in a tmux session | Freebuff CLI, tmux |
| `mach/brain/transcripts.py` | Reads the chat transcript the CLI writes | the CLI's own files |
| `mach/audio/tts.py` | Speaks the answer, reports the real level | Piper, `aplay` |
| `mach/server/app.py` | Serves the panel and pushes events to it | FastAPI, WebSocket |
| `web/` | The 7" panel | HTML, CSS, one JS file |

## Install on the Pi

Raspberry Pi 5 (4 GB is enough), Raspberry Pi OS Bookworm **64-bit**, a USB microphone and a
speaker on the 3.5 mm jack or USB.

```bash
git clone <this repo> ~/Machssistant && cd ~/Machssistant
bash scripts/setup.sh   # install, autostart, portrait, selftest
freebuff login          # the CLI needs your account
```

`setup.sh` runs `install.sh`, turns on autostart, turns the panel to portrait and runs the
selftest. `install.sh` alone makes a virtual environment, installs Node.js and the Freebuff
CLI in `~/.local`, downloads the two models (about 100 MB), raises swap to 2 GB, and enables
two user services: `mach` (the daemon) and `mach-kiosk` (Chromium, full screen). Logs:
`journalctl --user -u mach -f`.

## Scripts

| Script | What it does |
|---|---|
| `scripts/setup.sh` | First-time setup: install, autostart, portrait, selftest |
| `scripts/install.sh` | Packages, Python environment, models, config, swap, services |
| `scripts/autostart.sh on\|off\|status` | Start Mach at every login, or stop it |
| `scripts/mach.sh start\|stop\|restart\|status\|logs` | Control the two services |
| `scripts/selftest.sh` | Check the hardware and every part Mach needs |
| `scripts/rotate.sh [degrees]` | Put the panel in portrait |
| `scripts/remote.sh` | Open the panel, tmux and VNC to your Tailscale network |
| `scripts/uninstall.sh [--purge]` | Remove the services, Python environment, models, kiosk profile; `--purge` also deletes `config.toml`, `~/mach` and the token |

All scripts are safe to run twice.

## Run it by hand

```bash
mach                 # daemon + panel on http://127.0.0.1:8765
mach ui              # panel only, no microphone, no voice: good for working on the UI
mach ask "what is 12 times 9" --no-speech
mach say "Mach is online."
mach transcribe test.wav     # 16 kHz mono wav, to test the ears
mach remote          # the addresses another computer can use
mach selftest
```

## Watch it and control it from another computer

Mach runs as the `noah` user on the Pi, and it acts for that user: Freebuff reads and writes
files, runs commands, and reads what they print, inside `~/mach/workspace`. To watch that
happen from your own machine, and to take over the Pi when you want to, put both machines in
one Tailscale network. Tailscale is a private network between your own devices: no open
router ports, and only your devices can reach the Pi.

```bash
bash scripts/remote.sh          # on the Pi, in this folder
```

The script installs Tailscale and tmux, joins the tailnet, turns on Tailscale SSH for
`noah`, writes the panel token to `~/.config/mach/token`, sets `[server] host = "0.0.0.0"`,
restarts the daemon, and turns on the Pi's VNC server, pinned to the tailnet address. It
prints four addresses:

| Address | What you get |
|---|---|
| `http://<pi>:8765/?k=<token>` | the panel, live, on your screen |
| `ssh -t noah@<pi> tmux attach -t mach` | Freebuff's own terminal: every command as it runs, and you can type into it |
| `ssh noah@<pi>` | a shell on the Pi, to take control |
| `vnc://<pi>:5900` | the Pi desktop: the same screen as the touch panel. Answers on the tailnet address only |

Freebuff runs inside a tmux session, so attaching shows the real terminal, not a copy: colour,
layout, the CLI's own dialogs. You can type into it, which is the only way to share one
Freebuff, because it locks your profile to one instance. Leave with Ctrl-B then D; the session
keeps running and Mach keeps using it. If you and Mach type at the same moment the input line
can mix: your half-typed text is joined to Mach's question, and Mach's question is broken.
Watch first and type second. The chat is shared too, so a message you send in that session
can become the answer Mach speaks. The pane stays at 140x45 whatever size your terminal is,
so joining cannot reflow the screen under Mach.

Mach marks the session it starts. If a tmux session with that name already exists and Mach
did not start it, Mach stops with a message instead of typing into it: that session may be
your shell, and a question typed into a shell is a command.

Any address that is not the Pi itself must send the token, and the server will not bind to a
network without one. `mach remote` prints these addresses from the Pi. The token comes from
`MACH_TOKEN`, then `[server] access_token`, then the token file.

## How the Freebuff part works

The Freebuff CLI has no headless or JSON mode (upstream issue #947). It is a terminal UI and
nothing else. So Mach does what a person would: it starts the CLI in a tmux session, types
the question, and presses Enter. Because it is tmux, you can attach to that same session and
work alongside it.

Mach does not parse the terminal screen: the layout cannot mislead it. It reads the transcript
the CLI already writes:

```
~/.config/manicode/projects/<project>/chats/<timestamp>/chat-messages.json
```

That file holds the user message, the assistant messages, `isComplete`, and every tool block
with its name, input and output. Mach turns those tool blocks into the action chain you see on
the screen. If the CLI's screen ever changes, only sending is affected, and Mach says so
instead of guessing.

## Configuration

`config.toml` (made from `config.example.toml` by the installer):

- `[wake] phrase` and `alternates`: what counts as "Mach".
- `[brain] instruction`: the words wrapped around your question so answers suit speech.
- `[brain] max_speech_words`: how much of a long answer is spoken. The rest stays on screen.
- `[brain] tmux_session`: the session the CLI runs in. `tmux attach -t <name>` joins it.
- `[voice] model` and `length_scale`: another Piper voice, or a faster delivery.
- `[memory] max_rss_mb`: when the Freebuff process is too big, Mach restarts it between runs.
- `[brain] workspace`: the folder Mach may act in, `~/mach/workspace` by default. Set it to
  `~` to let Mach work anywhere in the noah account. Watch it in Freebuff's own terminal:
  `ssh -t <user>@<pi> tmux attach -t mach`.

## Memory on a 4 GB Pi

At rest: daemon ~150 MB, Vosk ~100 MB, Piper ~150 MB, Chromium ~400 MB. The Freebuff CLI is the
variable one (0.5–1.5 GB while it works). Mach uses the small Vosk model, one Freebuff instance,
and a memory guard that restarts the CLI when it passes `warn_rss_mb`.

## Limits

- The words "Mach" is one short syllable, and offline keyword spotting is not perfect. The
  hold-to-talk button on the screen always works, and is the fastest way to talk in a loud room.
- Freebuff needs a logged-in account and a network connection, and it shows ads in its own
  terminal, which Mach keeps off screen.
- One Freebuff instance per machine: it locks your profile.

## Notes

- `PRODUCT.md` and `DESIGN.md` hold the product truth and the design system of the panel.
- `web/fonts/Archivo.ttf` is Archivo (OFL), self-hosted so the panel renders with no network.
- Voice models: Piper `en_US-lessac-medium` is for personal use; check the voice's MODEL_CARD
  before shipping this to other people.

# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: Python 3.11 daemon + vanilla HTML/CSS/JS in Chromium kiosk. Chosen because the
device is a Raspberry Pi 5 with 4 GB RAM: no Electron, no frontend framework, no CDN at
runtime. The UI is served from 127.0.0.1 and rendered full-screen on the 7" panel.

## Users

One person, at home, at a desk, a workbench or a kitchen counter, within arm's reach of the
screen and within speaking distance of the microphone. Hands may be busy, or the person is
looking at something else. They ask a question out loud and expect an answer out loud, with
the screen as the proof of what was done.

## Product Purpose

Mach is a voice assistant appliance. It wakes on the word "Mach", sends the spoken question to
the Freebuff CLI running on the same device, reads the result back, and speaks it. The screen
shows the question, the work Freebuff performs, and the answer. Success: a question asked from
across the room gets a correct, short, spoken answer, and the screen explains how it was found.

## Positioning

Mach is not another chat window with a microphone. Its answer is produced by a real coding
agent with tools on the device, and the device shows that work as it happens. No cloud speech,
no wake-word account, no API key: wake word, speech-to-text and speech synthesis all run on
the Pi.

## Operating Context

- Raspberry Pi 5 (4 GB), Raspberry Pi OS Bookworm 64-bit, official 7" touchscreen rotated to
  portrait (480 x 800 logical pixels).
- One USB microphone and one speaker; the person speaks from 1-3 m away.
- The Freebuff CLI is logged in on the device and needs a network connection. It shows ads in
  its own terminal UI, which the person never sees: Mach drives it on a hidden PTY.
- The person touches the screen with a finger, standing, sometimes in a bright kitchen.
- One assistant, one account, one device. No multi-user, no remote access.

## Capabilities and Constraints

- Wake word "Mach" by offline keyword spotting (Vosk); hold-to-talk on screen always available.
- Question transcribed offline (Vosk), answer synthesised offline (Piper).
- The Freebuff CLI has **no headless or JSON mode**. Mach types into its terminal UI through a
  PTY and reads the authoritative transcript the CLI writes to
  `~/.config/manicode/projects/<project>/chats/<id>/chat-messages.json`.
- Answers are spoken in at most a few sentences; the full text stays on screen.
- Freebuff's tool blocks are surfaced as an action chain (what was read, run, searched).
- Memory is the binding constraint. Small models only, one Freebuff instance only, and the
  daemon guards memory before and after a run.
- Undecided: hardware for the microphone/speaker; whether a wake-word model is trained later.

## Brand Commitments

The name is Mach, after the Mach number: the speed of sound, the ratio of a speed to the speed
of sound. The device is a measuring instrument for speech, not a chatbot toy. Voice in the UI
is terse, declarative and technical: it names the state and the action, and it never jokes
about a failure.

## Evidence on Hand

- Transcript format, verified on this machine: `chat-messages.json` is an array of
  `{variant: "user"|"ai", blocks: [...]}`; blocks are `text`, `tool` (with `toolName`, `input`,
  `output`), and `ask-user`; the last ai message carries `isComplete`.
- Installed on this machine: Freebuff CLI 0.2.38, `aplay`/`arecord`, Chromium.
- No photographs, no customer quotes, no benchmarks. Do not fabricate any.

## Product Principles

1. The voice is the interface; the screen is the instrument panel that proves the answer.
2. Never invent progress. Show the real work Freebuff reports, or show nothing.
3. One honest state at a time, in words and in the needle, never in colour alone.
4. Every failure names the cause and the recovery on screen, and says it out loud.
5. Runs on a 4 GB machine at arm's length: small models, few dependencies, no cloud speech.

## Accessibility & Inclusion

Body text at 7:1 contrast on its ground. Touch targets at least 48 px. No meaning carried by
colour alone. Motion respects `prefers-reduced-motion`. The answer is always available as
selected text on screen, so a person who cannot hear still gets the full response.

---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: []
---

# Screen: the 7" panel (web/index.html)

Mode: Operate. The person must get an answer, and hear it.

Audience and job: one person within arm's reach of a portrait 480x800 touch panel, sometimes in
daylight, sometimes lamplight, hands possibly busy. They speak, wait, listen, and glance down to
check what was done.

Action: say "Mach", or hold the talk button. Read the answer, or hear it.

Constraints: Chromium kiosk, no network at runtime, 4 GB Pi 5, touch targets 48 px or more, no
cloud font, no framework.

## Direction contract

THESIS: Mach is an instrument that measures a conversation, not a chat window. The screen
refuses the two category defaults, the glowing orb and the message bubble: one real gauge
reports the state in words and in a needle, and the answer arrives as printed prose under the
chain of work that produced it.

OWN-WORLD: Enamel ground `#E8E6DF`, ink `#14171A`, one dark plate `#171B1E` that holds the gauge,
and a single signal red `#B8341D` that belongs only to the moving part and the stop control.
Archivo from one variable file: width 80 for numerals, 100 for prose. Language of components:
1.5 px rules, 2 px radii, 4 px square ticks, tabular figures, hairline separators.

STORY: I said "Mach". The needle opened, hunted while Freebuff worked, and the answer appeared
and was spoken. I can see exactly what it read and ran.

FIRST VIEWPORT: at 480x800 the shell is four bands. Masthead 30 px: `Mach` wordmark left, clock
and state word right, 1.5 px rule below. Gauge plate 235 px: a 51-tick arc over 124 degrees with
labels 0.0 to 1.0, a red needle with a tail, and a readout row of a 32 px tabular Mach number at
left with `MACH`, and the state caption at right. Log in the middle: with nothing yet,
`Say "Mach".` at 30 px, one line of explanation, one uppercase hint. Dock 62 px at the bottom,
separated by a 1.5 px rule: an outlined `HOLD TO TALK` control filling the width, and a red
square `Stop` that appears only while Mach is working.

FORM: pinned by the approved plan, so no roll ran: the Machmeter, the airspeed instrument
reading 0.00 to 1.00 in units of the speed of sound. seed: none (unavailable).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the
verdict, DESIGN.md, and every shipping raster carrying its provenance.

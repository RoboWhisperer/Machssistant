---
name: Mach
description: The instrument panel of a voice assistant that speaks what Freebuff finds.
colors:
  enamel: "#E8E6DF"
  enamel-deep: "#DDDBD3"
  ink: "#14171A"
  ink-muted: "#3F4548"
  ink-faint: "#5A6063"
  rule: "#C7C5BB"
  plate: "#171B1E"
  plate-ink: "#EDEAE2"
  plate-dim: "#8C9295"
  signal-red: "#B8341D"
  signal-red-plate: "#C23A22"
typography:
  number:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "32px"
    fontWeight: 600
    lineHeight: 0.95
    letterSpacing: "-0.01em"
    fontVariation: "\"wdth\" 80"
  lead:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "30px"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.02em"
    fontVariation: "\"wdth\" 92"
  answer:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "18.5px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "-0.004em"
  question:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "15.5px"
    fontWeight: 500
    lineHeight: 1.38
  label:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "10.5px"
    fontWeight: 700
    letterSpacing: "0.14em"
    fontVariation: "\"wdth\" 92"
  stamp:
    fontFamily: "Archivo, Helvetica Neue, system-ui, sans-serif"
    fontSize: "10.5px"
    fontWeight: 600
    letterSpacing: "0.1em"

rounded:
  plate: "2px"
  control: "2px"
  hairline: "0"
spacing:
  xs: "6px"
  sm: "10px"
  md: "14px"
  lg: "18px"
  column: "44px"
components:
  talk-button:
    backgroundColor: "{colors.enamel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "62px"
    typography: "{typography.label}"
  talk-button-pressed:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.enamel}"
    rounded: "{rounded.control}"
    height: "62px"
  stop-button:
    backgroundColor: "{colors.enamel}"
    textColor: "{colors.signal-red}"
    rounded: "{rounded.control}"
    size: "62px"
  gauge-plate:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.plate-ink}"
    rounded: "{rounded.plate}"
  log-entry:
    backgroundColor: "{colors.enamel}"
    textColor: "{colors.ink}"
    padding: "15px 0 0"
---

# Design System: Mach

## Overview

**Creative North Star: "The Machmeter"**

Mach is a measuring instrument for a conversation. The panel is the face of a gauge that reads
the speed of a spoken exchange: at rest the needle parks below zero, while Mach listens it opens
to the room, while Freebuff works it hunts across the scale, and while Mach speaks the needle
rides the real level of its own voice. The name is the unit, the unit is the scale, and the scale
is the only ornament on the surface.

The world is a printed instrument face, not a chat app. Enamel ground, ink text, one dark plate
that holds the dial, and a single signal red that belongs to the moving part and to the control
that stops it. Answers arrive as printed prose under the chain of work that produced them, so a
person can see the answer land over the evidence. There are no bubbles, no avatars, no glowing
orb, and no gradient anywhere.

Surface strategy is deliberately quiet, because the thing is used at arm's length, in daylight
and in lamplight, by a person who is often doing something else. Density is high inside one
entry (a stamp, a question, a thin chain of actions, a paragraph) and generous between entries.
Motion exists to report state, never to decorate.

**Key Characteristics:**
- One dark instrument plate on an enamel page; everything else is ink on enamel.
- The needle is the only moving part, and it moves on real levels.
- One signal red per screen, and only for the needle and Stop.
- Hairline rules and square ticks; 2 px corners; no shadow anywhere.
- Answers are prose that can be selected, copied and read again.

## Colors

A dry, printed palette: two neutrals that look like paper and ink, one graphite plate, and a red
that appears only where a machine is in motion.

### Primary
- **Signal Red** (#B8341D): the Stop control, the hub of the gauge, and the failure state of a
  warning or notice. It never fills a surface and never appears twice in the same glance.
- **Signal Red on Graphite** (#C23A22): the needle arm and its tail. The same signal, printed on
  the dark plate, is set lighter so it keeps 3:1 against the graphite; a marking on a dark field
  is lighter than the same marking on paper.

### Neutral
- **Enamel** (#E8E6DF): the page. A warm grey-green white, like a painted instrument face, chosen
  over pure white so a 7" panel at full brightness does not glare in a kitchen.
- **Enamel Deep** (#DDDBD3): reserved for a pressed or inset surface. Defined, rarely used.
- **Ink** (#14171A): body text, rules, the wordmark, the pressed state of the talk control.
- **Ink Muted** (#3F4548): the question line and secondary prose.
- **Ink Faint** (#5A6063): timestamps, action targets, hints. Never below 4.5:1.
- **Rule** (#C7C5BB): hairlines between entries, scrollbar thumb, underline of a quiet button.
- **Plate** (#171B1E): the dial face. The only dark surface on the screen.
- **Plate Ink** (#EDEAE2) and **Plate Dim** (#8C9295): scale numbers and tick marks, at 50% and
  92% opacity respectively, so the scale recedes behind the needle.

### Named Rules
**The One Red Rule.** Signal Red is the needle and the Stop control. It is not a link colour, not
a heading colour, not an accent on a card. If two red things are visible at once, one of them is
wrong.

**The Daylight Rule.** The page stays light. Darkness belongs to the plate, which is small and
reads as a hole in the paper, not as a theme.

## Typography

**Display Font:** Archivo (variable, width axis 62–125, self-hosted `web/fonts/Archivo.ttf`, OFL)
**Body Font:** the same file at width 100
**Label Font:** the same file at width 92, uppercase, tracked

**Character:** one family doing three jobs by width alone. Narrow, tight numerals read as
engraved instrument markings; normal width carries prose at a size a person can read standing
up; the slightly narrow uppercase works as the machine's labels. Nothing is decorated, and
nothing needs a second family.

### Hierarchy
- **Number** (600, 32px, line 0.95, width 80, tabular): the Mach reading in the plate. The largest
  thing on the screen, because it is the measurement.
- **Lead** (600, 30px, line 1.08, width 92, tracking -0.02em): the empty-state invitation only.
- **Answer** (400, 18.5px, line 1.5): what Mach says, in prose. Maximum measure about 46
  characters at 480 px, so an answer becomes three or four comfortable lines.
- **Question** (500, 15.5px, line 1.38, Ink Muted): what the person asked, quieter than the answer.
- **Label** (700, 10.5px, tracking 0.14em, uppercase): verbs in the action chain, the talk control,
  the state word.
- **Stamp** (600, 10.5px, tracking 0.1em, tabular): the time on each entry.

### Named Rules
**The One Family Rule.** No second typeface. Width and weight carry every distinction; a second
family would read as a second voice on a device that has exactly one.

**The Readable At Arm's Length Rule.** Nothing a person must read for meaning goes below 10.5px,
and prose never goes below 15px.

## Layout

One column, 18px side padding, four bands, no scrolling of the page itself.

- **Masthead** (30 px): wordmark left, clock right, 1.5 px ink rule below.
- **Gauge plate** (about 235 px): full content width, 2 px corners. The dial arc spans 124° over
  a 448×220 viewBox with a 170 px outer radius; the readout row below it holds the 32 px number
  and the state word at the two ends.
- **Log** (flexible): the only scrolling region. Entries are left-aligned with a 44 px stamp
  column; the action chain and the answer hang off that same column so every line of an entry
  shares one left edge.
- **Dock** (62 px controls plus a 1.5 px rule): the talk control fills the width, with a 62 px
  square Stop beside it while Mach works.

Spacing rhythm: 6 px inside a control row, 10 px between a question and its actions, 14 px
between bands, 18 px between entries. Space above a heading is always larger than below it.

Responsive: the sheet is fluid from 400 to 800 CSS px wide and is tuned at 480×800 (the official
7" panel in portrait). Above 520 px the padding, the answer size, the number and the controls
grow one step; above 900 px tall the log gains air. The dial scales with the plate because it is
drawn in a viewBox, so no breakpoint can push it out of proportion.

## Elevation & Depth

There is no shadow anywhere, and there is no blur. Depth comes from two devices only: the dark
plate, which sits behind the dial like a printed field on the paper, and hairline rules, which
separate bands and entries. A shadow would read as a web page pretending to be an object; a
panel this small needs to look like one continuous surface.

## Shapes

Squared, thin, printed. Corners are 2 px on the plate and on both controls, and 0 on nothing
else. Rules are 1 px for entry separators and 1.5 px for the two structural bands. Marks are
square: a 4 px tick leads each action, a 3 px mark separates the state word, a 7 px hub with a
3.2 px red core anchors the needle. The arc, the ticks and the dial numbers are the only curves
allowed, and every one of them means a value.

## Components

### Dial (signature)
The one piece of the interface that could not belong to any other product. A half-circle scale
of 51 ticks in a 124° sweep, numbered 0.0 to 1.0 every ten ticks in tabular Archivo at width 88.
The needle is a 2.4 px Signal Red arm from a 7 px hub, with a short counterweight tail, parked at
-70° (outside the scale, the way an airspeed needle sits below zero at rest) and driven to the
live level of the microphone or the voice. Its `transform` is the only animated property.

### Buttons
- **Shape:** 2 px corners, 1.5 px border, 62 px high.
- **Talk:** enamel fill, ink border, ink uppercase label at 0.16em with a 1.9 px stroked
  microphone glyph. Pressed: ink fill, enamel text, 90 ms linear swap, no scale.
- **Stop:** 62 px square, enamel fill, Signal Red border and glyph, shown only in Working and
  Speaking.
- **Focus:** a 2 px Signal Red ring at 2 px offset, keyboard only.

### Log entry
A stamp column, a question line, an optional action chain, and an answer paragraph, all sharing
one 44 px left edge. Entries are separated by a 1 px rule and 18 px of air, with a 180 ms rise
on arrival.

### Action chain
A dense list of tool calls between the question and the answer: a 4 px square tick, a tracked
uppercase verb, then the target in Ink Faint, truncated with an ellipsis at 52 characters. Nine
pixel rows, one per call. While a call has no result it shows a 3 px pulse; if it failed, the
tick and the target turn Signal Red. More than three calls collapse behind a quiet underlined
toggle that reads "N actions".

### Notice
A stamped line in the log for anything the machine must say about itself: a missing model, a
warning, an error, a stopped run. Uppercase 9 px tag in the stamp column, 12.5 px text, Ink
Muted, Signal Red for errors.

## Do's and Don'ts

### Do:
- **Do** keep the needle on real data. If there is no level, park it.
- **Do** put state in words as well as in motion: READY, LISTENING, WORKING, SPEAKING, ERROR,
  OFFLINE.
- **Do** keep body text at 7:1 or better and label text at 4.5:1 or better.
- **Do** let an answer be selected and copied, and keep the full text on screen when the voice
  says only the first sentences.
- **Do** keep touch targets at 48 px or larger; the current minimum is the 62 px control.
- **Do** honour `prefers-reduced-motion` by removing the entry rise and the pulses, never the
  needle.

### Don't:
- **Don't** add a card, a bubble, an avatar, or a rounded container to hold a message.
- **Don't** introduce a second accent colour, a gradient, a glass panel, or a glow.
- **Don't** use a spinner. Progress is the chain of real actions, or nothing.
- **Don't** set the body in a monospace face; the labels and the tabular figures already carry
  the technical register.
- **Don't** put a kicker above a heading, or a number above a label that only repeats it.
- **Don't** let the plate grow dark-theme large; it is a field on the paper, never the page.

"""Turn an answer into something worth hearing.

The screen shows everything. The voice gets the short version: no code, no URLs, no
markdown, and a hard word limit so a long report does not become a monologue.
"""

from __future__ import annotations

import re

_FENCE = re.compile(r"```.*?```", re.S)
_INLINE = re.compile(r"`([^`]*)`")
_LINK = re.compile(r"\[([^\]]+)\]\((?:[^)]+)\)")
_URL = re.compile(r"https?://\S+")
_HEAD = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_BULLET = re.compile(r"^\s{0,3}[-*+]\s+", re.M)
_NUM = re.compile(r"^\s{0,3}\d+[.)]\s+", re.M)
_QUOTE = re.compile(r"^\s{0,3}>\s?", re.M)
_EMPH = re.compile(r"(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1")
_WS = re.compile(r"[ \t]+")
_BLANK = re.compile(r"\n{2,}")


def _plain(text: str) -> str:
    text = _FENCE.sub(" (code omitted) ", text)
    text = _INLINE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _URL.sub("the link on screen", text)
    text = _HEAD.sub("", text)
    text = _BULLET.sub("", text)
    text = _NUM.sub("", text)
    text = _QUOTE.sub("", text)
    text = _EMPH.sub(r"\2", text)
    text = text.replace("|", " ").replace("\\", " ")
    text = _WS.sub(" ", text)
    text = _BLANK.sub(" ", text)
    return text.strip()


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def to_speech(text: str, max_words: int = 70) -> str:
    """Speakable version of `text`, cut at a sentence boundary when possible."""
    plain = _plain(text or "")
    if not plain:
        return ""
    words = plain.split()
    if len(words) <= max_words:
        return plain

    kept: list[str] = []
    count = 0
    for sentence in _sentences(plain):
        n = len(sentence.split())
        if kept and count + n > max_words:
            break
        kept.append(sentence)
        count += n
        if count >= max_words * 0.75:
            break
    spoken = " ".join(kept) if kept else " ".join(words[:max_words])
    if not spoken.endswith((".", "!", "?")):
        spoken = spoken.rstrip(" ,;:") + "."
    if len(spoken.split()) < len(words):
        spoken += " The rest is on screen."
    return spoken


def says_stop(text: str) -> bool:
    words = re.findall(r"[a-z']+", (text or "").lower())
    return bool(words) and words[0] in ("stop", "cancel", "quiet", "enough", "halt")


def strip_wake(text: str, phrase: str, alternates: tuple[str, ...] = ()) -> str:
    """Remove a leading wake word so "Mach, what time is it" asks about the time."""
    if not text:
        return ""
    words = text.strip().split()
    if not words:
        return ""
    names = {phrase.lower(), *alternates}
    if words[0].lower().strip(",").strip() in names:
        words = words[1:]
        if words and words[0].lower() in ("what", "who", "when", "where", "why", "how",
                                          "is", "are", "can", "could", "do", "does", "did",
                                          "tell", "give", "show", "find", "search", "run",
                                          "please", "please,"):
            pass
        else:
            pass
    return " ".join(words).lstrip(", ").strip()

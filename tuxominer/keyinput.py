"""Keyboard helpers that survive input methods (IBus, fcitx) on pygame 2 / SDL2.

On some Linux desktops (e.g. Linux Mint with IBus and the Hungarian layout)
letter keys arrive as KEYDOWN events whose ``key`` is 0 (K_UNKNOWN) and the
character is only in ``event.unicode``.  Arrow keys, Esc and Enter are not
affected.  TuxoMiner therefore

* calls ``pygame.key.stop_text_input()`` after opening the window (and only
  turns text input on while the player types a name), and
* matches letter commands by ``event.key``, then ``event.unicode``, then the
  physical scancode (only when the key code is unknown).
"""
from __future__ import annotations

import pygame


def _scan(letter: str):
    return getattr(pygame, f"KSCAN_{letter.upper()}", None)


def is_key(event, key: int, letters: str = "") -> bool:
    """True for a KEYDOWN of ``key`` (a pygame K_* constant) or of one of ``letters``."""
    if getattr(event, "type", None) != pygame.KEYDOWN:
        return False
    k = getattr(event, "key", None)
    if k == key:
        return True
    uni = getattr(event, "unicode", "") or ""
    if letters and len(uni) == 1 and uni in letters:
        return True
    if letters and k in (0, None, getattr(pygame, "K_UNKNOWN", 0)):
        sc = getattr(event, "scancode", None)
        if sc is not None and any(sc == _scan(ch) for ch in letters if ch.isalpha()):
            return True
    return False


def letter(event) -> str:
    """The command letter of a KEYDOWN (lower case), or '' – works with IBus-style events."""
    if getattr(event, "type", None) != pygame.KEYDOWN:
        return ""
    k = getattr(event, "key", 0) or 0
    if pygame.K_a <= k <= pygame.K_z:
        return chr(k)
    uni = (getattr(event, "unicode", "") or "").lower()
    if len(uni) == 1 and "a" <= uni <= "z":
        return uni
    sc = getattr(event, "scancode", None)
    if k == 0 and sc is not None:
        for ch in "abcdefghijklmnopqrstuvwxyz":
            if sc == _scan(ch):
                return ch
    return ""


def disable_text_input() -> None:
    try:
        pygame.key.stop_text_input()
    except (AttributeError, pygame.error):
        pass


def enable_text_input() -> None:
    try:
        pygame.key.start_text_input()
    except (AttributeError, pygame.error):
        pass

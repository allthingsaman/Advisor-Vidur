"""Numbers said plainly, the Indian way: "about 78 lakh", not "77,96,304".

Used in everything Vidur sends to people. Exact numbers stay in the database.
"""
from __future__ import annotations


def plain(n, about: bool = False) -> str:
    """12 -> "12"; 4,560 -> "4,600"; 45,300 -> "45 hazaar"; 2,45,000 -> "2.5 lakh"; 77,96,304 -> "78 lakh";
    3,20,00,000 -> "3.2 crore". With about=True a rounded number gets "about " in front."""
    if n is None:
        return "?"
    n = float(n)
    sign, n = ("-" if n < 0 else ""), abs(n)
    if n < 1000:
        text, rounded = f"{round(n):,}", False
    elif n < 10_000:
        text, rounded = f"{round(n, -2):,.0f}", round(n, -2) != n
    elif n < 99_500:
        text, rounded = f"{round(n / 1000)} hazaar", True
    elif n < 99_50_00_0:
        lakh = n / 1_00_000
        text, rounded = (f"{lakh:.1f}".rstrip("0").rstrip(".") if lakh < 10 else f"{round(lakh)}") + " lakh", True
    else:
        crore = n / 1_00_00_000
        text, rounded = (f"{crore:.1f}".rstrip("0").rstrip(".") if crore < 10 else f"{round(crore)}") + " crore", True
    return ("about " if about and rounded else "") + sign + text


def hours(minutes) -> str:
    """Watch time in hours, plainly: 29,808 minutes -> "497 hours"."""
    h = (minutes or 0) / 60
    return f"{h:.1f} hours" if h < 10 else f"{plain(h)} hours"


def cut(text: str, n: int) -> str:
    """A title shortened at a word, with "…" when something was left out: never cut in the middle of a word."""
    text = " ".join(str(text or "").split())
    if len(text) <= n:
        return text
    head = text[: n - 1]
    if " " in head:
        head = head[: head.rfind(" ")]
    return head.rstrip(" |·,:-/") + "…"

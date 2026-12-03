"""A small document model, written out twice: Markdown (for AI agents) and one self-contained HTML page (for the
phone). Text may use **bold** and [words](link); everything else is escaped. No outside files or fonts.
"""
from __future__ import annotations

import html
import re

BOLD = re.compile(r"\*\*(.+?)\*\*")
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


class Doc:
    def __init__(self, title: str):
        self.title = title
        self.blocks: list[tuple] = []

    def h2(self, text):
        self.blocks.append(("h2", text))

    def h3(self, text):
        self.blocks.append(("h3", text))

    def p(self, text):
        if text:
            self.blocks.append(("p", text))

    def note(self, text):
        if text:
            self.blocks.append(("note", text))

    def ul(self, items):
        items = [i for i in items if i]
        if items:
            self.blocks.append(("ul", items))

    def table(self, head: list[str], rows: list[list[str]]):
        if rows:
            self.blocks.append(("table", head, rows))


def _md_cell(text) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def markdown(doc: Doc) -> str:
    out = [f"# {doc.title}", ""]
    for b in doc.blocks:
        kind = b[0]
        if kind == "h2":
            out += [f"## {b[1]}", ""]
        elif kind == "h3":
            out += [f"### {b[1]}", ""]
        elif kind == "p":
            out += [b[1], ""]
        elif kind == "note":
            out += [f"> {b[1]}", ""]
        elif kind == "ul":
            out += [f"- {i}" for i in b[1]] + [""]
        elif kind == "table":
            out += ["| " + " | ".join(_md_cell(h) for h in b[1]) + " |", "|" + "---|" * len(b[1])]
            out += ["| " + " | ".join(_md_cell(c) for c in row) + " |" for row in b[2]] + [""]
    return "\n".join(out).rstrip() + "\n"


def _inline(text) -> str:
    t = html.escape(str(text), quote=False)
    t = LINK.sub(lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}">{m.group(1)}</a>', t)   # already escaped
    return BOLD.sub(r"<b>\1</b>", t)


CSS = """
:root { --bg:#fbfaf7; --fg:#1d1d1f; --mute:#6b6b70; --line:#e4e1da; --accent:#8a3b12; --soft:#f3efe6; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#151514; --fg:#ecebe8; --mute:#a3a29d; --line:#33322f; --accent:#f0a46c; --soft:#22211f; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:16px/1.55 -apple-system, "Segoe UI", Roboto,
  "Noto Sans", sans-serif; }
main { max-width:760px; margin:0 auto; padding:20px 16px 60px; }
h1 { font-size:1.45rem; line-height:1.25; margin:.2em 0 .6em; }
h2 { font-size:1.2rem; margin:2em 0 .6em; padding-top:.8em; border-top:2px solid var(--line); color:var(--accent); }
h3 { font-size:1.02rem; margin:1.4em 0 .4em; }
p, ul { margin:.4em 0 .9em; }
ul { padding-left:1.2em; }
li { margin:.25em 0; }
a { color:var(--accent); }
.note { background:var(--soft); border-left:3px solid var(--accent); padding:.55em .8em; margin:.6em 0 1em;
  color:var(--mute); font-size:.93rem; }
.wrap { overflow-x:auto; margin:.4em 0 1em; -webkit-overflow-scrolling:touch; }
table { border-collapse:collapse; font-size:.9rem; min-width:100%; }
th, td { border-bottom:1px solid var(--line); padding:.45em .55em; text-align:left; vertical-align:top; }
th { background:var(--soft); font-weight:600; white-space:nowrap; }
"""


def page(doc: Doc) -> str:
    body = [f"<h1>{_inline(doc.title)}</h1>"]
    for b in doc.blocks:
        kind = b[0]
        if kind in ("h2", "h3"):
            body.append(f"<{kind}>{_inline(b[1])}</{kind}>")
        elif kind == "p":
            body.append(f"<p>{_inline(b[1])}</p>")
        elif kind == "note":
            body.append(f'<div class="note">{_inline(b[1])}</div>')
        elif kind == "ul":
            body.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in b[1]) + "</ul>")
        elif kind == "table":
            head = "".join(f"<th>{_inline(h)}</th>" for h in b[1])
            rows = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>" for row in b[2])
            body.append(f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>')
    return ("<!DOCTYPE html>\n<html lang=\"hi-Latn\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html.escape(doc.title)}</title><style>{CSS}</style></head><body><main>\n"
            + "\n".join(body) + "\n</main></body></html>\n")

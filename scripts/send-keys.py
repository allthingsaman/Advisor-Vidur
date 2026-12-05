#!/usr/bin/env python3
"""Send named keys from your key file to the server's ~/.hermes/.env. Only the names are ever shown.

    python3 scripts/send-keys.py INSTAGRAM_APP_ID INSTAGRAM_APP_SECRET
    python3 scripts/send-keys.py --dry-run INSTAGRAM_APP_ID          which names would go; sends nothing

The key file is $VIDUR_KEYS_FILE (default ~/Desktop/Vishwakarma/MyApiKeys.env), the server is $VIDUR_HOST (default
vidur). The values travel only through the SSH link's input: never on screen, never in a file on this computer.
The server replaces lines with the same names and keeps everything else (mode 600).
"""
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

REMOTE = r'''
import os, re, sys, tempfile
path = os.path.expanduser("~/.hermes/.env")
new = dict(l.split("=", 1) for l in sys.stdin.read().splitlines() if "=" in l)
if not new:
    sys.exit("nothing received")
old = open(path).read().splitlines() if os.path.exists(path) else []
pat = re.compile(r"^\s*(export\s+)?(%s)\s*=" % "|".join(map(re.escape, new)))
keep = [l for l in old if not pat.match(l)]
while keep and not keep[-1].strip():
    keep.pop()
out = keep + [""] + ["%s=%s" % kv for kv in new.items()]
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".env.")
os.fchmod(fd, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("\n".join(out) + "\n")
os.replace(tmp, path)
for k in new:
    print("  %-24s set" % k)
'''


def read_env(path: Path) -> dict:
    values = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
        if m:
            values[m.group(1)] = m.group(2).strip().strip("'\"")
    return values


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    names = [a for a in argv if not a.startswith("--")]
    if not names:
        print(__doc__)
        return 2
    path = Path(os.environ.get("VIDUR_KEYS_FILE", "~/Desktop/Vishwakarma/MyApiKeys.env")).expanduser()
    src = read_env(path)
    missing = [n for n in names if not src.get(n)]
    for n in names:
        print(f"  {n:24s} {'missing in ' + str(path) if n in missing else 'found'}")
    if missing:
        return 1
    if dry:
        print("Dry run: nothing sent.")
        return 0
    host = os.environ.get("VIDUR_HOST", "vidur")
    payload = "\n".join(f"{n}={src[n]}" for n in names) + "\n"
    # ssh hands the server's shell one line, so the code is quoted as one word (unquoted, its lines broke apart)
    r = subprocess.run(["ssh", host, "python3 -c " + shlex.quote(REMOTE)], input=payload, text=True)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""The public address Instagram fetches a post's picture from (his yes, 5 Dec 2026).

Instagram's API takes a picture only by a public address. Vidur puts each card in an empty public GitHub repo of the
owner's that nothing else uses (instagram.media.repo, like git@github.com:<user>/vidur-media.git), through a deploy key
on the server that can write to that one repo and nothing else (instagram.media.key; scripts/media-key.sh makes it and
prints what to paste into the repo's Settings → Deploy keys, with "Allow write access" ticked).

Each picture goes in a folder of its day. Pictures older than instagram.media.keep_days (7) are taken out, and the repo
always holds a single commit (each push replaces it), so it never grows. The address is instagram.media.url plus the
file's path (https://raw.githubusercontent.com/<user>/vidur-media/main/<day>/<file>).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from .. import keys, net

WORK = "media-repo"
AUTHOR = re.compile(r"(.+?)\s*<([^<>\s]+@[^<>\s]+)>")
DAY_DIR = re.compile(r"\d{4}-\d{2}-\d{2}")
README = ("# Pictures for Instagram posts\n\nVidur puts the picture of each Instagram post here, so Instagram can fetch "
          "it. Pictures older than a week are taken out by themselves.\n")


class MediaError(Exception):
    """The picture could not be put online. The text says why, safe to show."""


def setup_problem(settings) -> str:
    """'' when pictures can be put online, else what is missing, in plain words."""
    repo = str(settings.get("instagram.media.repo") or "").strip()
    url = str(settings.get("instagram.media.url") or "").strip()
    if not repo or not url:
        return ("the picture repo is not set: make an empty public GitHub repo (like vidur-media), run "
                "scripts/media-key.sh, add the key it prints as a deploy key with write access, then set "
                "instagram.media.repo and instagram.media.url")
    if not url.startswith("https://"):
        return "instagram.media.url must start with https://"
    if not key_file(settings).is_file():
        return f"the deploy key {key_file(settings)} is not on this machine: run scripts/media-key.sh"
    return ""


def key_file(settings) -> Path:
    return Path(str(settings.get("instagram.media.key") or "~/.ssh/vidur_media")).expanduser()


def _env(settings) -> dict:
    return {**os.environ, "GIT_SSH_COMMAND": f"ssh -i {key_file(settings)} -o IdentitiesOnly=yes "
                                             "-o StrictHostKeyChecking=accept-new -o BatchMode=yes"}


def can_push(settings, run=subprocess.run) -> str:
    """'' when the repo answers to the deploy key (git ls-remote, no change made), else why not, in plain words."""
    problem = setup_problem(settings)
    if problem:
        return problem
    try:
        r = run(["git", "ls-remote", str(settings.get("instagram.media.repo")).strip()], env=_env(settings),
                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"git could not reach the picture repo ({type(e).__name__})"
    if r.returncode != 0:
        why = [x for x in (r.stderr or r.stdout or "").strip().splitlines() if not x.startswith("Warning:")]
        return ("git could not reach the picture repo (" + keys.scrub(why[0] if why else f"exit {r.returncode}")[:160]
                + "): make sure the repo exists and has the deploy key from scripts/media-key.sh, with write access")
    return ""


def _git(work: Path, args: list, env: dict, run, timeout: int = 60) -> subprocess.CompletedProcess:
    r = run(["git", "-C", str(work), *args], env=env, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise MediaError(keys.scrub(f"git {args[0]} failed: {(r.stderr or r.stdout or '').strip()[:200]}"))
    return r


def author(settings) -> tuple[str, str]:
    """Whose name is on the picture repo's one commit: `instagram.media.author` ("Name <address>"), else the repo's
    owner (from its address) with GitHub's private address for that name. Never a made-up name: GitHub links an
    address to whoever owns it (until 1.9.0 the commits said "vidur@users.noreply.github.com", and GitHub showed a
    stranger's account called vidur; his word, 6 Dec 2026: "that's not us … you could use my account")."""
    m = AUTHOR.fullmatch(str(settings.get("instagram.media.author") or "").strip())
    if m:
        return m.group(1).strip(), m.group(2)
    owner = re.search(r"github\.com[:/]([A-Za-z0-9-]+)/", str(settings.get("instagram.media.repo") or ""))
    return (owner.group(1), f"{owner.group(1)}@users.noreply.github.com") if owner else ("Vidur", "vidur@localhost")


LOCK_WAIT = 300                   # seconds an upload waits for another one to finish
PUSH_TRIES = 2                    # a push that fails is tried once more, a few seconds later


@contextlib.contextmanager
def _one_at_a_time(work: Path, wait_s: int = LOCK_WAIT):
    """Only one upload at a time, across every Vidur job and tap (16 Dec 2026: two ✅ taps on Reels a few seconds
    apart pushed at once, and the second failed with "cannot lock ref": Reels #9, #12, #16 and #17 never went out)."""
    work.mkdir(parents=True, exist_ok=True)
    with open(work.parent / f"{WORK}.lock", "w") as f:
        end = time.time() + wait_s
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() > end:
                    raise MediaError("another upload has been running for 5 minutes; try again") from None
                time.sleep(1)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def put(settings, home, path: str, now: int | None = None, run=subprocess.run, fetch=net.get,
        wait=time.sleep) -> str:
    """Put one picture online and return its public address, once it answers. Raises MediaError."""
    problem = setup_problem(settings)
    if problem:
        raise MediaError(problem)
    from .. import db
    db.release()                          # the push takes seconds: no database write is held meanwhile
    now = int(now or time.time())
    src = Path(path)
    if not src.is_file():
        raise MediaError(f"The picture {src.name} is missing.")
    work = Path(home) / WORK
    with _one_at_a_time(work):
        _push(settings, work, src, now, run, wait)
    return _answers(settings, src, now, fetch, wait)


def _push(settings, work: Path, src: Path, now: int, run, wait) -> None:
    """Copy the file into the repo's folder of its day and push the repo's one commit."""
    work.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    keep = max(1, int(settings.get("instagram.media.keep_days") or 7))
    for d in work.iterdir():                              # the week's pictures stay, older ones go
        if d.is_dir() and DAY_DIR.fullmatch(d.name) and d.name < (today - dt.timedelta(days=keep)).isoformat():
            shutil.rmtree(d)
    dest = work / today.isoformat() / src.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    (work / "README.md").write_text(README, encoding="utf-8")
    env = _env(settings)
    repo = str(settings.get("instagram.media.repo")).strip()
    if not (work / ".git").exists():
        _git(work, ["init", "-q", "-b", "main"], env, run)
        _git(work, ["remote", "add", "origin", repo], env, run)
    else:
        _git(work, ["remote", "set-url", "origin", repo], env, run)
    _git(work, ["add", "-A"], env, run)
    has_head = run(["git", "-C", str(work), "rev-parse", "--verify", "-q", "HEAD"], env=env, capture_output=True,
                   text=True, timeout=30).returncode == 0
    name, email = author(settings)
    _git(work, ["-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-q",
                *(["--amend", "--reset-author"] if has_head else []),
                "-m", f"Pictures for Instagram posts (the last {keep} days)"], env, run)
    for n in range(PUSH_TRIES):
        try:
            _git(work, ["push", "-q", "-f", "origin", "main"], env, run, timeout=120)
            break
        except MediaError:
            if n + 1 >= PUSH_TRIES:
                raise
            wait(5)


def _answers(settings, src: Path, now: int, fetch, wait) -> str:
    """The file's public address, once it gives back this file. Raises MediaError."""
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    url = str(settings.get("instagram.media.url")).strip().rstrip("/") + f"/{today.isoformat()}/{src.name}"
    # The address answers when it gives back this file: its first bytes, whatever the file is. Until 12 Dec 2026 it
    # had to start like a JPEG, so a Reel's MP4 never passed, though it was online (every ✅ Approve on a Reel
    # failed with "its address does not answer yet").
    with src.open("rb") as f:
        head = f.read(64)
    for _ in range(12):                                   # a new file answers within seconds; give it a minute
        try:
            r = fetch(url, timeout=60)
            if r.status == 200 and r.body[:len(head)] == head:
                return url
        except net.NetError:
            pass
        wait(5)
    thing = "video" if src.suffix.lower() in (".mp4", ".mov") else "picture"
    raise MediaError(f"The {thing} was pushed but its address does not answer yet: {url}")

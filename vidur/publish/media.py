"""The public address Instagram fetches a post's picture from (his yes, 5 Dec 2026).

Instagram's API takes a picture only by a public address. Vidur puts each card in an empty public GitHub repo of the
owner's that nothing else uses (instagram.media.repo, like git@github.com:<user>/vidur-media.git), through a deploy key
on the server that can write to that one repo and nothing else (instagram.media.key; scripts/media-key.sh makes it and
prints what to paste into the repo's Settings → Deploy keys, with "Allow write access" ticked).

Each day has a branch of its own that holds only that day's pictures, so the address is
https://raw.githubusercontent.com/<user>/vidur-media/<day>/<file>. A push sends the new file and nothing else, and a day
older than instagram.media.keep_days (7) goes by deleting its branch, so the repo never grows. `main` holds the README.

Until 1.24.1 the whole week was one commit that each push replaced. Git can't tell that a replaced commit's files are
already there, so every picture sent the whole week again: 94 MB by 25 Dec 2026, which took longer than the 2 minutes a
push gets. Posts, memes and Reels stopped from that evening on (docs/building.md, 1.24.1).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from .. import keys, net

WORK = "media-repo"
AUTHOR = re.compile(r"(.+?)\s*<([^<>\s]+@[^<>\s]+)>")
DAY_DIR = re.compile(r"\d{4}-\d{2}-\d{2}")
RAW = re.compile(r"(https://raw\.githubusercontent\.com/[^/]+/[^/]+)/(?:refs/heads/)?[^/]+/?")
README = ("# Pictures for Instagram posts\n\nVidur puts the picture of each Instagram post here, so Instagram can fetch "
          "it. Each day's pictures are on the branch of that day, and a day older than a week is taken out by itself.\n")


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
    if not RAW.fullmatch(url):
        return ("instagram.media.url must be the picture repo's raw address, like "
                "https://raw.githubusercontent.com/<user>/vidur-media/main")
    if not key_file(settings).is_file():
        return f"the deploy key {key_file(settings)} is not on this machine: run scripts/media-key.sh"
    return ""


def key_file(settings) -> Path:
    return Path(str(settings.get("instagram.media.key") or "~/.ssh/vidur_media")).expanduser()


def _env(settings) -> dict:
    return {**os.environ, "GIT_SSH_COMMAND": f"ssh -i {key_file(settings)} -o IdentitiesOnly=yes "
                                             "-o StrictHostKeyChecking=accept-new -o BatchMode=yes "
                                             "-o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"}


def _run(cmd: list, timeout: float | None = None, **kw) -> subprocess.CompletedProcess:
    """subprocess.run, but a command that takes too long is stopped with everything it started: `git push` runs ssh,
    and stopping git alone left that ssh sending for minutes, next to the next try (26 Dec 2026)."""
    kw.pop("capture_output", None)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def can_push(settings, run=_run) -> str:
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


def _git(work: Path, args: list, env: dict, run, timeout: int = 60) -> str:
    """One git command in the repo's folder; its output. Raises MediaError, worded so that a failure of the network is
    known as one (drafts.passing) and the post is tried again."""
    what = next((a for a in args if not a.startswith("-") and "=" not in a), "")
    try:
        r = run(["git", "-C", str(work), *args], env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise MediaError(f"git {what} timed out after {timeout} seconds") from None
    except OSError as e:
        raise MediaError(f"git {what} could not run ({type(e).__name__})") from None
    if r.returncode != 0:
        raise MediaError(keys.scrub(f"git {what} failed: {(r.stderr or r.stdout or '').strip()[:200]}"))
    return (r.stdout or "").strip()


def author(settings) -> tuple[str, str]:
    """Whose name is on the picture repo's commits: `instagram.media.author` ("Name <address>"), else the repo's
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
PUSH_TIME = 120                   # seconds one push gets (one picture or video, not the week: 1.24.1)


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


def put(settings, home, path: str, now: int | None = None, run=_run, fetch=net.get,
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


def _day(settings, now: int) -> dt.date:
    return dt.datetime.fromtimestamp(now, settings.tz).date()


def _ref(work: Path, name: str, env: dict, run) -> str:
    """The commit a branch of the folder's repo points at, '' when there is none. A git that fails raises: taken for
    "none", it would start the day's branch again and drop the pictures already on it."""
    return _git(work, ["for-each-ref", "--format=%(objectname)", f"refs/heads/{name}"], env, run)


def _commit(settings, work: Path, src: Path, name: str, branch: str, parent: str, message: str, env: dict, run) -> str:
    """Add one file to a branch of the folder's repo, on top of `parent` ('' = the branch's first commit). Built from
    git's own parts, so no picture is copied into the folder and no branch is checked out."""
    index = work / ".git" / "vidur-index"
    index.unlink(missing_ok=True)
    env = {**env, "GIT_INDEX_FILE": str(index)}
    if parent:
        _git(work, ["read-tree", parent], env, run)
    blob = _git(work, ["hash-object", "-w", "--no-filters", "--", str(src.resolve())], env, run)
    _git(work, ["update-index", "--add", "--cacheinfo", f"100644,{blob},{name}"], env, run)
    tree = _git(work, ["write-tree"], env, run)
    who, email = author(settings)
    new = _git(work, ["-c", f"user.name={who}", "-c", f"user.email={email}", "commit-tree", tree,
                      *(["-p", parent] if parent else []), "-m", message], env, run)
    _git(work, ["update-ref", f"refs/heads/{branch}", new], env, run)
    return new


def _send(work: Path, branch: str, env: dict, run, wait) -> None:
    for n in range(PUSH_TRIES):
        try:
            _git(work, ["push", "-q", "-f", "origin", f"refs/heads/{branch}:refs/heads/{branch}"], env, run,
                 timeout=PUSH_TIME)
            return
        except MediaError:
            if n + 1 >= PUSH_TRIES:
                raise
            wait(5)


def _push(settings, work: Path, src: Path, now: int, run, wait) -> None:
    """Add the file to its day's branch and push that branch: only the new file travels. The day's first upload also
    takes out the days that are over."""
    work.mkdir(parents=True, exist_ok=True)
    today = _day(settings, now).isoformat()
    env = _env(settings)
    repo = str(settings.get("instagram.media.repo")).strip()
    if not (work / ".git").exists():
        _git(work, ["init", "-q", "-b", "main"], env, run)
        _git(work, ["remote", "add", "origin", repo], env, run)
    else:
        _git(work, ["remote", "set-url", "origin", repo], env, run)
    if not _ref(work, "main", env, run):           # a new repo: main first, so GitHub makes it the default branch
        _readme(settings, work, env, run, wait)
    before = _ref(work, today, env, run)
    _commit(settings, work, src, src.name, today, before, f"Pictures of {today}", env, run)
    _send(work, today, env, run, wait)
    if not before:
        with contextlib.suppress(MediaError, OSError):      # the picture is online: tidying never stops the post
            _tidy(settings, work, now, env, run, wait)


def _readme(settings, work: Path, env: dict, run, wait) -> None:
    """main holds the README and nothing else."""
    (work / "README.md").write_text(README, encoding="utf-8")
    _commit(settings, work, work / "README.md", "README.md", "main", "", "Pictures for Instagram posts", env, run)
    _send(work, "main", env, run, wait)


def _tidy(settings, work: Path, now: int, env: dict, run, wait) -> None:
    """Take out the days older than keep_days: their branches on GitHub and here, and what the versions before 1.24.1
    left (the week's folders here, and the week in main once its last day is over)."""
    keep = max(1, int(settings.get("instagram.media.keep_days") or 7))
    oldest = (_day(settings, now) - dt.timedelta(days=keep)).isoformat()
    for d in work.iterdir():
        if d.is_dir() and DAY_DIR.fullmatch(d.name) and d.name < oldest:
            shutil.rmtree(d)
    there = {x.split("refs/heads/", 1)[1].strip()
             for x in _git(work, ["ls-remote", "--heads", "origin"], env, run).splitlines() if "refs/heads/" in x}
    here = set(_git(work, ["for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads"], env, run).split())
    over = sorted(x for x in there | here if DAY_DIR.fullmatch(x) and x < oldest)
    for day in over:
        if day in there:
            _git(work, ["push", "-q", "origin", f":refs/heads/{day}"], env, run)
        if day in here:
            _git(work, ["update-ref", "-d", f"refs/heads/{day}"], env, run)
    week = [x for x in _git(work, ["ls-tree", "--name-only", "refs/heads/main"], env, run).split() if
            DAY_DIR.fullmatch(x)]
    if week and max(week) < oldest:
        _readme(settings, work, env, run, wait)
    if over or week:                               # the disk: what no branch holds any more goes from the folder's repo
        _git(work, ["reflog", "expire", "--expire=now", "--expire-unreachable=now", "--all"], env, run)
        _git(work, ["gc", "-q", "--prune=now"], env, run, timeout=PUSH_TIME)


def _answers(settings, src: Path, now: int, fetch, wait) -> str:
    """The file's public address, once it gives back this file. Raises MediaError."""
    url = f"{RAW.fullmatch(str(settings.get('instagram.media.url')).strip()).group(1)}/{_day(settings, now)}/{src.name}"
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

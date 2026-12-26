"""Vidur's own small AI calls: Groq writes, Gemini checks, and a backup model stands behind both.

Every call is kept small on purpose (the cap is a setting, about 6,000 tokens), because the free
services count tokens per minute. The key pool decides which key takes each call.
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
from dataclasses import dataclass

from . import net
from .keys import KeyPool, NoKey, scrub

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
TRIES_PER_MODEL = 3
GEMINI_BUSY_TRIES = 2       # a Gemini model that is busy (HTTP 5xx) this many times in one ask is left for the spare:
#                             Google counts a busy reply against the free day (VD-001 laptop trial, 22 Dec 2026: the
#                             key's 21st Hydrogen call was refused for quota after 17 busy replies and 3 answers), and a
#                             try right after a busy reply was answered only 3 times in 21. The meme job tries again
#                             half an hour later (memes.Busy).


class AIError(Exception):
    """No model gave a usable answer. The message says what each one replied, with no key in it."""


class TooBig(AIError):
    """The request is over the size cap. Split the job into smaller calls."""


@dataclass
class Reply:
    text: str
    service: str
    model: str
    key_name: str
    tokens: int
    seconds: float
    finish: str = ""          # why the model stopped (Gemini's finishReason, else finish_reason); see CUT


# A reply that stopped because it ran out of room (VD-001, 22 Dec 2026): a thinking model's thinking counts against
# maxOutputTokens, so a small room can end with half an answer, or none.
CUT = ("MAX_TOKENS", "length")
# Groq says the same thing in another way when it was asked for JSON: HTTP 400 "Failed to validate JSON" with an empty
# failed_generation (26 Dec 2026: 298 of 300 tokens went into thinking, so there was no JSON to check). Until 1.24.2 it
# was counted as "failed", and the news posts' writer looked broken when it only had no room.
NO_ROOM = "json_validate_failed"

# Functions that only pass a call on: the step a call is counted under is the first function above them.
PASS_ON = frozenset({"ask", "ask_json", "_ask", "_ask_checker", "_see", "_look", "_opinions", "see", "_asked", "embed",
                     "first_answer", "<lambda>", "note", "watch_note", "_note", "say"})


def step() -> str:
    """The step that asked for this AI call, like "memewriter.pairwise" or "experiments.design": the first calling
    function outside this module that isn't only passing the call on (PASS_ON). No caller has to name itself."""
    f = sys._getframe(1)
    while f is not None:
        mod, name = f.f_globals.get("__name__", ""), f.f_code.co_name
        if mod != __name__ and name not in PASS_ON:
            return f"{mod.rsplit('.', 1)[-1]}.{name}"[:80]
        f = f.f_back
    return "?"


def outcome(status: int, text: str = "", finish: str = "", slow: bool = False) -> str:
    """What one call came to, for the counter (keys.OUTCOMES). status 0: no answer came (slow: it timed out)."""
    if status == 0:
        return "busy" if slow else "failed"
    if status == 400 and finish in CUT:
        return "cut"
    if status == 200:
        return "cut" if finish in CUT else "ok" if str(text or "").strip() else "failed"
    if status == 429:
        return "limited"
    return "busy" if status >= 500 else "failed"


def note(pool, key, model: str, result: str, tokens: int = 0, where: str | None = None) -> None:
    """Count a call on the pool (a stand-in pool without a counter is left alone). A count never stops a call."""
    counter = getattr(pool, "note", None)
    if counter is None:
        return
    try:
        counter(key, model, where or step(), result, tokens)
    except Exception:            # noqa: BLE001
        pass


# A role's model lent to another role as its spare only from what the role itself can spare today (VD-001): the meme
# judge borrowed the meme writer's model when its own ran out, and from 20 Dec 2026 the writer found nothing left.
KEEPERS = {"meme_writer": "the meme writer"}


def chain(settings, role: str, backup: bool = True) -> list[tuple[str, dict]]:
    """(role name, its model) in the order they are asked: the role's own model, then its spare or spares (a role
    name or a list of them; ai.backup when none is named), each model once."""
    first = settings.get(f"ai.{role}")
    if not isinstance(first, dict) or not first.get("service"):
        raise AIError(f"No AI model has the role '{role}' (ai.{role} in vidur.yaml).")
    out = [(role, first)]
    if backup:
        spares = first.get("spare") or "backup"
        for name in spares if isinstance(spares, list) else [spares]:
            c = settings.get(f"ai.{name}")
            if isinstance(c, dict) and c.get("service") and c.get("model") and \
                    all((c["service"], c["model"]) != (x["service"], x["model"]) for _, x in out):
                out.append((str(name), c))
    return out


def room(choice: dict) -> int:
    """The least room to answer this model gets (its setting "room", 0 when none): NVIDIA's big model reasons before it
    answers, and its reasoning counts against the room (VD-001 laptop trial, 22 Dec 2026: the meme shortlist's 4,000
    tokens were all reasoning, no answer)."""
    try:
        return max(0, int(choice.get("room") or 0))
    except (TypeError, ValueError):
        return 0


def kept(settings, pool, lender: str, service: str, model: str) -> str:
    """Why another role may not borrow this model now ("" when it may): the meme writer's model is lent only while
    more calls are left today than the writer still needs before the day turns (memes.writer_need)."""
    if lender not in KEEPERS or settings.get("limits.gemini.keep_for_writer") is False:
        return ""
    conn, left = getattr(pool, "conn", None), None
    try:
        left = pool.left(service, model)
        if left is None or conn is None:
            return ""
        from .publish import memes
        need = memes.writer_need(settings, conn, int(pool.clock()))
    except Exception:            # noqa: BLE001 - the estimate never stops a call
        return ""
    if left > need:
        return ""
    return f"kept for {KEEPERS[lender]} ({left} calls left today, it needs about {need})"


def est_tokens(text: str) -> int:
    """A rough token count without any library: about 4 bytes a token. Hindi letters are 3 bytes each,
    so Devanagari text rightly counts as heavier than Roman text."""
    return math.ceil(len(text.encode("utf-8")) / 4)


def ask(prompt: str, *, settings, pool: KeyPool, role: str = "writer", system: str = "",
        want_json: bool = False, max_out: int = 1500, temperature: float | None = None,
        reasoning: str | None = None, cap: int | None = None, backup: bool = True,
        image: bytes | None = None) -> Reply:
    """Ask the model that has this role (writer or checker); fall to the backup model if it can't answer.
    `cap`: a bigger size cap for one call that needs it (a video's transcript, read by Gemini, whose free limits are
    large); `backup=False` keeps such a call off the backup model, whose free limit per minute is small.
    `image`: a JPEG the model looks at with the prompt; only Gemini's models are asked then (10 Dec 2026: the meme's
    last look), a model of another service in the chain is passed over."""
    cap = cap or settings.get("ai.max_tokens_per_call")
    size = est_tokens(system) + est_tokens(prompt) + max_out
    if size > cap:
        raise TooBig(f"This call is about {size} tokens and the cap is {cap}. Split it into smaller calls.")
    models = chain(settings, role, backup)
    if temperature is None:
        temperature = 0.2 if role == "checker" else 0.7

    said, where = [], step()
    for name, choice in models:
        service, model = choice["service"], choice["model"]
        if image is not None and service != "gemini":
            said.append(f"{service} {model}: not asked to look at a picture")
            continue
        why_not = kept(settings, pool, name, service, model) if name != role else ""
        if why_not:
            said.append(f"{service} {model}: {why_not}")
            continue
        slow, busy, rested = 0, 0, False
        out = max(max_out, room(choice))     # a model that reasons out loud gets its own room (VD-001)
        for attempt in range(TRIES_PER_MODEL):
            try:
                key = pool.pick(service, model)
            except NoKey as e:
                wait = pool.soonest(service, model)
                if rested or wait is None or wait > SHORT_REST:
                    said.append(f"{service} {model}: {e}")
                    break
                rested = True       # every key rests for under a minute (a per-minute limit): one wait, then on
                pause(wait + 1)     # (9 Dec 2026: the laptop trial's writer fell to its spare at once)
                try:
                    key = pool.pick(service, model)
                except NoKey as e2:
                    said.append(f"{service} {model}: {e2}")
                    break
            started = time.time()
            try:
                r = _call(service, model, key, system, prompt, want_json, out, temperature,
                          {**choice, "reasoning": reasoning} if reasoning and choice.get("reasoning") else choice,
                          image)
            except net.NetError as e:
                pool.used(key)
                note(pool, key, model, outcome(0, slow=bool(SLOW.search(str(e)))), where=where)
                said.append(f"{service} {model}: {e}")
                if SLOW.search(str(e)):
                    slow += 1
                    if slow >= 2:       # it timed out twice: a third long wait won't help, the spare may
                        break
                _rest(attempt)
                continue
            text, tokens = _read(service, r)
            finish = _finish(service, r)
            pool.used(key, tokens=tokens)
            note(pool, key, model, outcome(r.status, text, finish), tokens, where=where)
            if r.status in (200, 400) and finish in CUT and (want_json or not text.strip()):
                # Out of room before the end (VD-001): half a JSON answer can't be read, and the same ask would be
                # cut again, so the next model answers instead.
                said.append(f"{service} {model}: cut off, it needed more room than {out} tokens")
                break
            if r.status == 200 and text.strip():
                return Reply(text.strip(), service, model, key.name, tokens, round(time.time() - started, 2), finish)
            problem = _problem(r) if r.status != 200 else "an empty reply"
            said.append(f"{service} {model}: HTTP {r.status}, {problem}")
            if r.status == 429:
                limit_hit(pool, key, model, r, problem)
            elif r.status >= 500:
                busy += 1
                if service == "gemini" and busy >= GEMINI_BUSY_TRIES:
                    break         # each busy reply costs a free call (GEMINI_BUSY_TRIES): the spare may answer
                _rest(attempt)    # the model is busy (Gemini's 503 "overloaded"): another key won't help, a pause may
            elif r.status in (401, 403):
                pool.block_for_today(key, "the service refused this key")
            elif r.status in (400, 404, 413, 422):
                break        # the request or the model is the problem: another key won't help
    raise AIError("No AI model answered. " + scrub(" | ".join(said)))


BUSY_PAUSE = (4, 12)        # seconds to wait after a busy or failed reply, before the next try
SHORT_REST = 75             # when every key rests at most this long, wait once for the first instead of the spare
SLOW = re.compile(r"time[d ]?out", re.I)


def waited(max_out: int, least: float = 60) -> float:
    """How long to wait for a reply: longer for a long answer. Until 1.16.0 every Gemini call had 60 seconds, and the
    meme writer (12 memes, up to 16,000 tokens out) timed out every time on the laptop trial (9 Dec 2026): a
    16,000-token answer gets 300 seconds, a 6,000-token one 120, a short one the old 60."""
    return max(least, min(300.0, max_out / 50))


def _rest(attempt: int) -> None:
    if attempt < len(BUSY_PAUSE):
        pause(BUSY_PAUSE[attempt])


pause = time.sleep           # the tests put a stand-in here


SEERS = ("gemini", "nvidia")     # the services whose models Vidur shows a picture to
LOOK_TIMEOUT = 40               # seconds: a look is answered in 1 to 8 (23 Dec 2026), a longer wait is a stuck one
LOOK_AGAIN = 30                 # when every model was busy and that took less than this many seconds, one more round
LOOKS = "picture_looks"         # meta: {"ok_at", "since", "fails", "why", "told"}, for the health check (health.pictures)
OK_EVERY = 600                  # an answered look is written down at most this often


class NoEyes(AIError):
    """No model that sees pictures could be reached: all busy, at their limit, or down. Nobody looked, so nothing may be
    held against the picture (1.24.0: from 18 to 23 Dec 2026 a dead service used up the tries of 335 memes)."""


def see(prompt: str, image: bytes, *, settings, pool: KeyPool, role: str = "looker", max_out: int = 600,
        backup: bool = True) -> Reply:
    """Ask the model that has this role about a picture (a small JPEG); every prompt asks for JSON. When it can't answer,
    its spares are asked in turn (1.24.0, 23 Dec 2026: NVIDIA's one model refused every picture from 18 Dec, "content
    safety screening is temporarily unavailable", and there was no other). `backup=False`: only the role's own model
    (the critic's second opinion). Raises NoEyes when no model could be reached, AIError when the models are set wrong."""
    models = [(n, c) for n, c in chain(settings, role, backup) if c["service"] in SEERS]
    if not models:
        raise AIError(f"no AI that can see pictures is set up (ai.{role} must be a Gemini or NVIDIA model that sees "
                      "pictures)")
    said, where, started = [], step(), time.time()
    for turn in range(2):
        for _, choice in models:
            got = _look(prompt, image, choice, pool, max(max_out, room(choice)), said, where)
            if got:
                if backup:
                    _looked(pool, True)
                return got
        if turn or time.time() - started > LOOK_AGAIN or not any("HTTP 5" in x for x in said):
            break
        pause(BUSY_PAUSE[0])
    why = scrub(" | ".join(dict.fromkeys(said)))
    if backup:
        _looked(pool, False, why)
    raise NoEyes("no AI that sees pictures answered: " + why)


def _look(prompt: str, image: bytes, choice: dict, pool, out: int, said: list, where: str) -> Reply | None:
    """One model asked about a picture, on the next key when a key is at its limit. None when it has no answer (why is
    added to `said`)."""
    service, model = choice["service"], choice["model"]
    for _ in range(TRIES_PER_MODEL):
        try:
            key = pool.pick(service, model)
        except NoKey as e:
            said.append(f"{service} {model}: {e}")
            return None
        started = time.time()
        try:
            r = _show(service, model, key, prompt, image, out)
        except net.NetError as e:
            pool.used(key)
            note(pool, key, model, outcome(0, slow=bool(SLOW.search(str(e)))), where=where)
            said.append(f"{service} {model}: {e}")
            return None
        text, tokens = _read(service, r)
        finish = _finish(service, r)
        pool.used(key, tokens=tokens)
        note(pool, key, model, outcome(r.status, text, finish), tokens, where=where)
        if r.status == 200 and text.strip():
            return Reply(text.strip(), service, model, key.name, tokens, round(time.time() - started, 2), finish)
        problem = _problem(r) if r.status != 200 else "an empty reply"
        said.append(f"{service} {model}: HTTP {r.status}, {problem}")
        if r.status == 429:
            limit_hit(pool, key, model, r, problem)
        elif r.status in (401, 403):
            pool.block_for_today(key, "the service refused this key")
        else:
            return None              # busy, or the request itself: another key won't help, another model may
    return None


def _show(service: str, model: str, key, prompt: str, image: bytes, out: int) -> net.Response:
    if service == "gemini":
        return _call(service, model, key, "", prompt, True, out, 0.1, {}, image, timeout=LOOK_TIMEOUT)
    import base64
    content = [{"type": "text", "text": prompt},
               {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image).decode()}}]
    body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": out,
            "temperature": 0.1, "chat_template_kwargs": {"enable_thinking": False}}
    return net.post_json(NVIDIA_URL, body, {"Authorization": f"Bearer {key.reveal()}"}, timeout=LOOK_TIMEOUT)


def _looked(pool, ok: bool, why: str = "") -> None:
    """Write down whether pictures are being looked at, for the health check. Never stops a call."""
    conn = getattr(pool, "conn", None)
    if conn is None:
        return
    from . import db
    try:
        now = int(pool.clock())
        was = db.get_meta(conn, LOOKS) or {}
        if ok:
            if was.get("fails") or now - int(was.get("ok_at") or 0) >= OK_EVERY:
                db.set_meta(conn, LOOKS, {"ok_at": now})
        else:
            db.set_meta(conn, LOOKS, {**was, "since": was.get("since") or now, "fails": int(was.get("fails") or 0) + 1,
                                      "why": why[:300]})
        conn.commit()
    except Exception:            # noqa: BLE001
        pass


EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"


def embed(texts: list[str], *, settings, pool: KeyPool, kind: str = "passage") -> list[list[float]]:
    """Meaning fingerprints (embeddings) of short texts, from the model that has the embedder role (NVIDIA's free
    embedding model). kind: "passage" for what is stored (a template's card), "query" for what is looked up (a joke
    idea). Raises AIError."""
    choice = settings.get("ai.embedder") or {}
    if choice.get("service") != "nvidia":
        raise AIError("no embedding model is set up (ai.embedder must be an NVIDIA embedding model)")
    texts = [str(t or " ")[:2000] for t in texts]
    said = []
    for _ in range(TRIES_PER_MODEL):
        try:
            key = pool.pick("nvidia")
        except NoKey as e:
            raise AIError(f"nvidia: {e}") from None
        body = {"model": choice["model"], "input": texts, "input_type": kind, "encoding_format": "float",
                "truncate": "END"}
        try:
            r = net.post_json(EMBED_URL, body, {"Authorization": f"Bearer {key.reveal()}"}, timeout=60)
        except net.NetError as e:
            pool.used(key)
            note(pool, key, choice["model"], outcome(0, slow=bool(SLOW.search(str(e)))))
            said.append(str(e))
            continue
        pool.used(key)
        note(pool, key, choice["model"], outcome(r.status, "x" if r.status == 200 else ""))
        if r.status == 200:
            try:
                data = sorted(r.json()["data"], key=lambda d: d.get("index", 0))
                vecs = [[float(x) for x in d["embedding"]] for d in data]
            except (net.NetError, KeyError, TypeError, ValueError):
                vecs = []
            if len(vecs) == len(texts):
                return vecs
            said.append("an answer without one fingerprint per text")
            continue
        said.append(f"HTTP {r.status}, {_problem(r)}")
        if r.status == 429:
            pool.block(key, _retry_after(r), "this key hit its limit")
        elif r.status in (400, 404, 413, 422):
            break
    raise AIError("nvidia embeddings: " + scrub(" | ".join(said)))


def ask_json(prompt: str, **kw):
    """Like ask(), for a JSON answer. Returns (the parsed answer, the Reply)."""
    reply = ask(prompt, want_json=True, **kw)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.text.strip())
    try:
        return json.loads(text), reply
    except ValueError:
        raise AIError(f"{reply.service} {reply.model} was asked for JSON and answered with something else.") from None


def _call(service, model, key, system, prompt, want_json, max_out, temperature, choice,
          image: bytes | None = None, timeout: float | None = None) -> net.Response:
    if service == "nvidia":
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": model, "messages": messages, "max_tokens": max_out, "temperature": temperature}
        return net.post_json(NVIDIA_URL, body, {"Authorization": f"Bearer {key.reveal()}"},
                             timeout=waited(max_out, 120))
    if service == "groq":
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": model, "messages": messages, "max_completion_tokens": max_out, "temperature": temperature}
        if choice.get("reasoning"):
            body["reasoning_effort"] = choice["reasoning"]
        if want_json:
            body["response_format"] = {"type": "json_object"}
        return net.post_json(GROQ_URL, body, {"Authorization": f"Bearer {key.reveal()}"},
                             timeout=waited(max_out))
    if service == "gemini":
        config = {"temperature": temperature, "maxOutputTokens": max_out}
        if want_json:
            config["responseMimeType"] = "application/json"
        if choice.get("reasoning"):              # how long it thinks first (1.24.2: the repo judge); its own level when not set
            config["thinkingConfig"] = {"thinkingLevel": choice["reasoning"]}
        parts = [{"text": prompt}]
        if image is not None:
            import base64
            parts.insert(0, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(image).decode()}})
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return net.post_json(GEMINI_URL.format(model=model), body, {"x-goog-api-key": key.reveal()},
                             timeout=timeout or waited(max_out))
    raise AIError(f"'{service}' is not an AI service Vidur's code can call.")


def _read(service: str, r: net.Response) -> tuple[str, int]:
    """The answer's text and the tokens the call used. Empty text when the reply holds no answer."""
    try:
        data = r.json()
        if service in ("groq", "nvidia"):
            text = data["choices"][0]["message"].get("content") or ""
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)       # some models put their thinking inline
            return text, int((data.get("usage") or {}).get("total_tokens") or 0)
        parts = data["candidates"][0]["content"].get("parts") or []
        return ("".join(p.get("text", "") for p in parts if not p.get("thought")),
                int((data.get("usageMetadata") or {}).get("totalTokenCount") or 0))
    except (net.NetError, KeyError, IndexError, TypeError, AttributeError, ValueError):
        return "", 0


def _finish(service: str, r: net.Response) -> str:
    """Why the model stopped: Gemini's finishReason ("STOP", "MAX_TOKENS" …), else the first choice's finish_reason
    ("stop", "length" …); "" when the reply doesn't say. Groq's NO_ROOM refusal is a "length" too."""
    try:
        data = r.json()
        if service == "groq" and r.status == 400:
            err = data.get("error") or {}
            return "length" if err.get("code") == NO_ROOM and not str(err.get("failed_generation") or "").strip() else ""
        if service in ("groq", "nvidia"):
            return str(data["choices"][0].get("finish_reason") or "")
        return str(data["candidates"][0].get("finishReason") or "")
    except (net.NetError, KeyError, IndexError, TypeError, AttributeError, ValueError):
        return ""


DAILY = re.compile(r"per ?day|daily|PerDay", re.I)


PER_MODEL = ("gemini",)      # services whose free limits are counted per model, not per key (17 Dec 2026)


def limit_hit(pool: KeyPool, key, model: str, r: net.Response, problem: str = "") -> None:
    """A 429: the key rests until the day's reset (the day's limit) or for the wait the answer gives (the minute's).
    On Gemini the limits are per model, so the key rests for that model only and still serves the others (17 Dec
    2026: one model's day rested whole keys, and the backup meme writer was locked out with them)."""
    daily = daily_limit(r, problem)
    if key.service in PER_MODEL and model:
        if daily:
            pool.block_model_for_today(key, model, f"this key used today's limit for {model}")
        else:
            pool.block_model(key, model, _retry_after(r), f"this key hit its limit for {model}")
    elif daily:
        pool.block_for_today(key, "this key used today's limit")
    else:
        pool.block(key, _retry_after(r), "this key hit its limit")


def daily_limit(r: net.Response, problem: str = "") -> bool:
    """Whether a 429 is the day's limit. Gemini's free keys take 20 calls a day per model (11 Dec 2026); its answer
    says so only in a quota id deep in the body ("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), past the
    message's first words, so until 12 Dec 2026 a spent key was read as a one-minute rest and tried again and again
    (key 1: 44 refusals in a day) while the keys after it were never reached."""
    if DAILY.search(problem or ""):
        return True
    try:
        return bool(DAILY.search(r.text or ""))
    except (net.NetError, AttributeError, TypeError, ValueError):
        return False


def _problem(r: net.Response) -> str:
    try:
        err = r.json().get("error")
        text = err.get("message") if isinstance(err, dict) else str(err)
    except (net.NetError, AttributeError):
        text = r.text
    return scrub((text or "no reason given").strip()[:160])


def _retry_after(r: net.Response) -> float:
    try:
        return min(3600.0, max(5.0, float(r.headers.get("retry-after", ""))))
    except ValueError:
        return 60.0

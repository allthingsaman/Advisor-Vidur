"""The Vidur plugin: a thin layer that hands Hermes Vidur's tools, commands and two guards.

Everything real lives in Vidur's own code (the `vidur` package next to this file). Data lives in
~/.hermes/vidur/, outside the plugin, so updating the plugin never touches it.

  Tools for the AI:   vidur_today, vidur_ideas, vidur_numbers, vidur_draft (saves a draft; cannot post),
                      vidur_linkedin (writes a LinkedIn draft in his voice; cannot post),
                      vidur_linkedin_edit (his change to a LinkedIn draft: new words, a new picture or both; sends
                      the new card with Post and Skip; cannot post),
                      vidur_pack ("G12 liya": marks the idea taken and makes its script pack),
                      vidur_business (scoreboard, goals, monetise tracker), vidur_goal (sets or drops a goal),
                      vidur_scout (the daily watches: shows a list, makes a keyword watch he asks for, hands a
                      clip to ClipKaro), vidur_learn (his rules from corrections, waiting for his yes; what was learned),
                      vidur_autodm_status (how the Instagram auto-DMs are going; read-only),
                      vidur_autodm_stop ("Oracle auto DM off": switches a named Instagram auto-DM off),
                      vidur_autodm_extend ("keep oracle one more day": more time, or on again after it ended),
                      vidur_instagram_edit ("no background image, redo this post": the post redrawn, its card again),
                      vidur_wish (a request no tool can do yet: noted for the next update),
                      vidur_autodm_start ("auto DM this reel <link>": starts one; only with the link in his own
                      message), vidur_autodm_text (his own DM, reply or link for one; only with them in his message),
                      vidur_fill (his answer to a draft's [gap?]; only with his words in his message; cannot post),
                      vidur_mail (an e-mail from his Gmail, to an address he typed; shows the card; cannot send)
                      vidur_linkedin_numbers (LinkedIn's analytics file he sent: saves each post's numbers;
                      read-only),
                      1.15.0, everything the server does, from his chat: vidur_make (a news post, meme or GIF meme
                      Reel on his topic, now: its card comes to his chat), vidur_settings (see or change Vidur's own
                      settings: times, counts, on/off; undo), vidur_jobs (pause, resume, run now or move a timed
                      job), vidur_command (Vidur's own safe commands, as Claude runs them over SSH). The changes and
                      runs only work on his own turn in the chat, never from a timed job.
  Commands, code only: /drafts [N], /post N [time], /skip N, /fill N <his words>, /linkedin [about], /photo N, /result N,
                      /linkedin_numbers,
                      /brief, /daily, /ideas [channel], /idea G12, /pack G12,
                      /alerts [on|off], /titlecheck, /week (the plan as files), /audit, /comments, /hitrate,
                      /score, /monetise, /goals, /target, /weekreview,
                      /clips, /news, /jobs (the scout's lists; "new" for a new one), /applied, /watches (list and
                      change them),
                      /clip N (a Clip Scout pick, ready for ClipKaro), /rule (his rules), /learned (what Vidur learned),
                      /autodm [name] [on|off], /autodm <reel link>, /autodm off <reel link> (the Instagram auto-DMs)
  Buttons (code only): Le liya / Chhodo on an idea, a button per idea or draft under a list, Post (one tap) / Skip on a
                      draft, a number per Clip Scout video, Use suggested / Use default / Stop /
                      +12 hours / Let it end on an auto-DM's cards, Applied / Skip on a ready job, Send / Skip on
                      an e-mail. Only the owner's taps count;
                      each does what its command does (vidur/buttons.py).
  Guards:             no terminal, files, code, browser or sending messages for the AI;
                      a voice note that came out in Urdu letters is transcribed again as Hindi
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import time
from pathlib import Path

try:                                    # inside Hermes: Vidur's code is a package next to this file
    from .vidur import (alerts, audit, autodm, buttons, cards, chatctl, comments, daily, db, goals, hitrate, ideas, keys, lang,
                        learn, monetise, paths, report, review, scoreboard, settings as settings_mod, titles, voice,
                        week)
    from .vidur.collect import analytics
    from .vidur.publish import critic, drafts, igpost, linkedin_file, telegram, writer
    from .vidur.scout import watches as scout
except ImportError:                     # the tests: Vidur's code from the repository
    from vidur import (alerts, audit, autodm, buttons, cards, chatctl, comments, daily, db, goals, hitrate, ideas, keys, lang,
                       learn, monetise, paths, report, review, scoreboard, settings as settings_mod, titles, voice,
                       week)
    from vidur.collect import analytics
    from vidur.publish import critic, drafts, igpost, linkedin_file, telegram, writer
    from vidur.scout import watches as scout


def analytics_text(settings, conn, home) -> str:
    return analytics.text(analytics.numbers(settings, conn, home))


log = logging.getLogger("vidur")

# Tools the AI may never use, whatever a setting says. Names that start with one of BLOCKED_PREFIXES too.
BLOCKED = frozenset("""terminal process execute_code read_file write_file patch search_files send_message
delegate_task computer_use image_generate""".split())
BLOCKED_PREFIXES = ("browser_", "computer_")
META_TOOLS = frozenset({"tool_call", "tool_describe"})     # Hermes' "call a tool by name" helpers
BLOCK_MESSAGE = ("Blocked by Vidur's rules: no terminal, files, code, browser or sending messages. "
                 "Answer without it, or say in one line what is missing. Posting happens only through the owner's /post "
                 "or his own Post button.")


def _open():
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    return home, settings, db.connect(home / paths.DB_FILE)


def _owner_ids() -> set[str]:
    env = {**keys.read_env_file("~/.hermes/.env"), **os.environ}
    return {x.strip() for x in env.get("TELEGRAM_ALLOWED_USERS", "").split(",") if x.strip()}


# --- the guards --------------------------------------------------------------------------------------------

def is_blocked(tool_name: str, args) -> bool:
    name = str(tool_name or "")
    if name in BLOCKED or name.startswith(BLOCKED_PREFIXES):
        return True
    if name in META_TOOLS:              # tool_call(name="terminal", ...) is the same as calling terminal
        inner = json.dumps(args, default=str) if not isinstance(args, str) else args
        return any(f'"{b}"' in inner for b in BLOCKED) or any(f'"{p}' in inner for p in BLOCKED_PREFIXES)
    return False


def guard(tool_name=None, args=None, **kwargs):
    try:
        if is_blocked(tool_name, args):
            log.info("vidur: blocked the tool %s", tool_name)
            return {"action": "block", "message": BLOCK_MESSAGE}
    except Exception:                   # when in doubt, block
        return {"action": "block", "message": BLOCK_MESSAGE}
    return None


def urdu_fix(user_message=None):
    """A voice note that came out in Urdu letters: the same note transcribed as Hindi, or None."""
    try:
        if not user_message or not voice.came_out_urdu(user_message):
            return None
        path = voice.audio_path(user_message)
        if path is None:
            return None
        home, settings, conn = _open()
        try:
            pool = keys.KeyPool.from_env(settings, conn)
            return voice.transcribe_hindi(pool, path)
        finally:
            conn.close()
    except Exception as e:              # never stop a reply because of this
        log.warning("vidur: urdu fix skipped: %s", e)
    return None


# His latest message, kept when each AI reply starts: the auto-DM tools act only on a link or a text that is in it,
# so nothing a web page or a stranger wrote can start an auto-DM or put words in one.
_HEARD = {"text": ""}


def heard() -> str:
    return _HEARD["text"]


def _in_heard(part: str) -> bool:
    """Is this text (spaces squeezed) in his latest message?"""
    want = " ".join(str(part or "").split())
    return bool(want) and want in " ".join(heard().split())


def _owner() -> str:
    """What Vidur calls the owner (owner.call_me), for the lines added to each message; "the owner" when unknown."""
    try:
        return settings_mod.owner_name(settings_mod.load(paths.home() / paths.SETTINGS_FILE))
    except Exception:
        return "the owner"


def before_reply(user_message=None, platform=None, **kwargs):
    """Runs before each AI reply. Keeps his message for the auto-DM tools' checks, and adds the line that says which
    language to reply in (the language of his message; English for a timed job), and for a voice note that came out
    in Urdu letters, the note heard again as Hindi."""
    try:
        text = user_message if isinstance(user_message, str) else ""
        timed = platform in ("cron", "subagent") or text.lstrip().startswith("[IMPORTANT: You are running as a "
                                                                             "scheduled cron job")
        _HEARD["text"] = "" if timed else text
        parts = []
        name = _owner()
        hindi = urdu_fix(text)
        if hindi:
            parts.append(f"This voice note came out in Urdu letters. The same note transcribed as Hindi: \"{hindi}\". "
                         f"Treat this as what {name} said.")
        rule = lang.reply_rule(text, platform, name)
        if rule:
            parts.append(rule)
        return {"context": "\n".join(parts)} if parts else None
    except Exception as e:              # never stop a reply because of this
        log.warning("vidur: language line skipped: %s", e)
    return None


# --- tools ---------------------------------------------------------------------------------------------------

def _tool(fn):
    def handler(params=None, **kwargs):
        try:
            return json.dumps({"ok": True, **fn(params or {})}, ensure_ascii=False)
        except Exception as e:
            log.warning("vidur: tool failed: %s", e)
            return json.dumps({"ok": False, "error": keys.scrub(f"{type(e).__name__}: {e}")[:300]})
    return handler


def tool_today(params):
    home, settings, conn = _open()
    try:
        return {"brief": report.morning(settings, conn, None, home, use_ai=False)}
    finally:
        conn.close()


def tool_ideas(params):
    home, settings, conn = _open()
    try:
        if (params.get("idea_id") or "").strip():
            return {"idea": cards.card(settings, conn, params["idea_id"]),
                    "note": "Show it as it is. Packs: vidur_pack, when the owner takes the idea."}
        now = int(time.time())
        week = ideas.week_of(now, settings.tz)
        want = (params.get("channel") or "").strip()
        rows = conn.execute("SELECT * FROM ideas WHERE week = ? AND state NOT IN ('off', 'skipped') "
                            "ORDER BY channel, kind, rating DESC",
                            (week,)).fetchall()
        lines = [ideas.check_line(conn)]
        for r in rows:
            if want and r["channel"] != want:
                continue
            facts = json.loads(r["facts"] or "{}")
            lines.append(f"{r['id']} · {r['channel']} · {'long' if r['kind'] == 'long' else 'Short'} · {ideas.rating_text(r)} · "
                         f"{r['role']} · {r['title']} · best as {facts.get('format')} · why: {r['why']}")
        return {"ideas": "\n".join(lines[:40]), "note": "Ids like M11 are what the owner uses. Packs are made on his laptop."}
    finally:
        conn.close()


def tool_numbers(params):
    home, settings, conn = _open()
    try:
        return {"numbers": analytics_text(settings, conn, home)}
    finally:
        conn.close()


def tool_draft(params):
    text = str(params.get("text") or "")
    home, settings, conn = _open()
    try:
        did = drafts.add(conn, text, made_by="vidur", signature=settings_mod.signature(settings))
    finally:
        conn.close()
    name = settings.get("publish.telegram_channel_name") or "his Telegram channel"
    return {"draft": did, "posted": False,
            "tell_owner": f"Draft #{did} for {name} is saved, not posted. He sees it exactly with /drafts {did} "
                         f"and posts it himself with /post {did}. You cannot post it."}


def tool_linkedin(params):
    home, settings, conn = _open()
    try:
        pool = keys.KeyPool.from_env(settings, conn)
        got = writer.write(settings, conn, pool, home, str(params.get("about") or "").strip() or None)
    finally:
        conn.close()
    return {"draft": got["id"], "posted": False, "text": got["text"], "check_before_posting": got["checks"],
            "tell_owner": f"LinkedIn draft #{got['id']} is saved, not posted. Show him the text exactly as it is and "
                         f"the checks. He sees it with its picture with /drafts {got['id']}, swaps the picture with "
                         f"/photo {got['id']}, and posts it himself with /post {got['id']} (or /post {got['id']} 5pm). "
                         "You cannot post it. When he answers one of its [gaps], use vidur_fill with his words; for "
                         "any other change (the words, the picture or both) use vidur_linkedin_edit."}


EDIT_TELL = ("The new card, with its picture and the Post and Skip buttons, is already in his chat. Tell him this in "
             "one short line. Don't repeat the card or paste the post. It is NOT posted: only his Post button or "
             "/post posts it.")


def tool_linkedin_edit(params):
    raw = str(params.get("draft") or "").strip().lstrip("#")
    home, settings, conn = _open()
    try:
        try:
            got = writer.edit(settings, conn, keys.KeyPool.from_env(settings, conn), home,
                              int(raw) if raw.isdigit() else None,
                              change=str(params.get("change") or ""), text=str(params.get("text") or ""),
                              idea=str(params.get("picture") or ""))
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is, in one line. Never send code, "
                                                   "HTML or a post to copy instead."}
        card = buttons.draft_card(settings, conn, home, got["id"])
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    if not rest:
        return {"reply": f"Draft #{got['id']} is changed (picture: {got['picture']}). Its new card, with Post and "
                         "Skip, is in your chat.", "tell_owner": EDIT_TELL}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is. It is NOT posted."}


def _hermes_image(raw: str) -> str:
    """The picture he replied to or sent, by its path in Hermes' own cache (only there: the tool reads nothing else)."""
    raw = str(raw or "").strip()
    if not raw:
        return ""
    cache = (Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "cache").resolve()
    try:
        real = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError):
        return ""
    return str(real) if real.is_file() and cache in real.parents else ""


def tool_instagram_edit(params):
    raw = str(params.get("draft") or "").strip().lstrip("#")
    home, settings, conn = _open()
    try:
        try:
            got = igpost.edit(settings, conn, home, keys.KeyPool.from_env(settings, conn),
                              int(raw) if raw.isdigit() else None, change=str(params.get("change") or ""),
                              image=_hermes_image(params.get("image")))
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is, in one line. Never send code, "
                                                   "HTML or a template instead, and never say you can't make pictures."}
        line = igpost.send_preview(settings, conn, home, got["id"])
        at = igpost._clock(settings, got["at"])
    finally:
        conn.close()
    kept = (f" The words stayed as they were: the new ones didn't pass the checks ({got['kept']})."
            if got.get("kept") else "")
    said = critic.line(got.get("critic"))
    kept += f" {said}." if said else ""
    kept += (f" Kept as your rule for every Instagram post from now on: {got['lesson']}." if got.get("lesson") else "")
    if not line:
        slides = f", a carousel of {got['slides']} slides" if (got.get("slides") or 1) > 1 else ""
        return {"reply": f"Post #{got['id']} is remade (look: {got['look']}{slides}, picture: {got['picture']}). Its new preview "
                         f"card with Post now and Skip is in your chat; with no tap it goes out at {at}.{kept}",
                "tell_owner": "The new card is already in his chat. Tell him this in one or two short lines; don't "
                              "repeat the card."}
    return {"reply": line + kept, "tell_owner": "Send him the reply exactly as it is."}


def _his_turn() -> bool:
    """A change or a run asked in his own chat message (not a timed job, not text from the web): his latest message
    is kept when each reply starts (before_reply)."""
    return bool(heard().strip())


NOT_HIS_TURN = {"reply": "", "tell_owner": "This works only when he asks for it in his own message. Ask him."}


def tool_make(params):
    kind = str(params.get("kind") or "post").lower().strip()
    if not _his_turn():
        return NOT_HIS_TURN
    home, settings, conn = _open()
    try:
        try:
            slug = chatctl.which_account(settings, conn, str(params.get("account") or ""))
            chatctl.when(settings, str(params.get("at") or ""), int(time.time()))
        except chatctl.ChatError as e:
            return {"reply": str(e), "tell_owner": "Ask him this in one line."}
        name = igpost.account_name(settings, conn, slug)
    finally:
        conn.close()
    topic = " ".join(str(params.get("topic") or "").split())[:300]
    chatctl.start_make(kind if kind in ("post", "meme", "reel") else "post", slug, topic, str(params.get("at") or ""))
    took = "3 to 5 minutes" if kind in ("meme", "reel") else "about 2 minutes"
    return {"reply": f"Making the {kind} on '{topic or 'today'}' for {name} now. Its card comes to your chat in {took}"
                     + (" and waits for your tap." if not params.get("at") else f", set for {params.get('at')} "
                        "unless you tap Skip.") + " If it can't be made, you get the reason there.",
            "tell_owner": "Tell him this in one short line. Do not write the post or meme yourself and do not give "
                          "ideas instead: the real card is on its way."}


def tool_settings(params):
    action = str(params.get("action") or "show").lower().strip()
    home, settings, conn = _open()
    try:
        if action == "show":
            return {"reply": "\n".join(chatctl.shown(settings, home, str(params.get("setting") or ""))),
                    "tell_owner": "Answer him from this in a few short lines (only what he asked about)."}
        if not _his_turn():
            return NOT_HIS_TURN
        try:
            if action == "undo":
                last = chatctl.undo(settings, home)
                return {"reply": f"Undone: {last['setting']} is back to "
                                 f"{json.dumps(last.get('chat_old') if last.get('was_set') else last.get('old'), ensure_ascii=False)}.",
                        "tell_owner": "Tell him in one line."}
            got = chatctl.change(settings, home, str(params.get("setting") or ""), params.get("value"),
                                 why=heard()[:200])
        except chatctl.ChatError as e:
            return {"reply": str(e), "tell_owner": "Tell him in one line, and what can be done instead."}
        return {"reply": f"Changed: {got['what']}: {json.dumps(got['old'], ensure_ascii=False)} → "
                         f"{json.dumps(got['new'], ensure_ascii=False)}. It counts from Vidur's next run; say 'undo' "
                         "to take it back.",
                "tell_owner": "Tell him in one or two short lines what changed."}
    finally:
        conn.close()


def tool_jobs(params):
    action = str(params.get("action") or "list").lower().strip()
    if action != "list" and not _his_turn():
        return NOT_HIS_TURN
    try:
        line = chatctl.job(action, str(params.get("job") or ""), str(params.get("time") or ""))
    except chatctl.ChatError as e:
        return {"reply": str(e), "tell_owner": "Tell him in one line."}
    return {"reply": line, "tell_owner": "Tell him in one or two short lines."}


def tool_command(params):
    if not _his_turn():
        return NOT_HIS_TURN
    try:
        out = chatctl.run_command(str(params.get("command") or ""))
    except chatctl.ChatError as e:
        return {"reply": str(e), "tell_owner": "Tell him in one line, and use another tool if one fits."}
    return {"reply": out, "tell_owner": "Answer what he asked from this output, in short plain lines. Never paste "
                                        "the whole output unless he asks for it."}


WISHES = "wishes.md"


def tool_wish(params):
    what = " ".join(str(params.get("what") or "").split())[:600]
    if not what:
        return {"reply": "", "tell_owner": "Say what he asked for, then call this again with it."}
    missing = " ".join(str(params.get("missing") or "").split())[:300]
    home = paths.home()
    day = time.strftime("%Y-%m-%d %H:%M")
    try:
        with open(home / WISHES, "a", encoding="utf-8") as f:
            f.write(f"- {day} · {what}" + (f" (missing: {missing})" if missing else "") + "\n")
    except OSError as e:
        return {"reply": f"I couldn't note it ({e}).", "tell_owner": "Send him the reply exactly as it is."}
    return {"reply": f"Noted for Vidur's next update: {what}",
            "tell_owner": "Tell him in one line that it is noted for the next update, and what you did now instead, "
                          "if anything. Never say you have no tool or can't."}


def make_pack(settings, conn, home, idea_id: str, via: str) -> str:
    """Mark the idea taken, make its pack on the server, and return the reply for Telegram."""
    return cards.take(settings, conn, home, idea_id, via)


def tool_pack(params):
    home, settings, conn = _open()
    try:
        reply = make_pack(settings, conn, home, str(params.get("idea_id") or ""), via="chat")
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is. The pack is made and saved; the full "
                                        "script is written on his laptop by Claude Code. Do not write the script."}


def tool_business(params):
    home, settings, conn = _open()
    try:
        return {"scoreboard": scoreboard.text(settings, conn), "goals": goals.text(settings, conn),
                "monetise": monetise.text(settings, conn),
                "note": "Numbers from Vidur's own data. Use them as they are; add no number of your own."}
    finally:
        conn.close()


def tool_goal(params):
    home, settings, conn = _open()
    try:
        drop = params.get("drop")
        reply = goals.command(settings, conn, f"drop {int(drop)}" if drop else str(params.get("goal") or ""))
        return {"result": reply}
    finally:
        conn.close()


def tool_scout(params):
    home, settings, conn = _open()
    try:
        now, action = int(time.time()), str(params.get("action") or "list").strip().lower()
        watch = str(params.get("watch") or "").strip()
        pool = keys.KeyPool.from_env(settings, conn)
        if action == "show":
            return {"list": scout.show(settings, conn, pool, home, watch or "news", now),
                    "tell_owner": "Send him the list exactly as it is. Add no item, number or link of your own."}
        if action == "add":
            at = scout.parse_time(params.get("time") or "9am")
            problem = scout.check_time(at)
            if problem:
                return {"result": problem}
            w = scout.add(conn, str(params.get("about") or ""), at, on=False, now=now, name=params.get("name"))
            sample, _ = scout.run(settings, conn, pool, home, w, now)
            return {"watch": w["id"], "on": False, "sample_list": sample,
                    "tell_owner": f"Watch {w['id']} is made but OFF until he says yes. Show him the sample list exactly "
                                 f"as it is, then ask with the clarify tool: \"Do you want a list like this every day at "
                                 f"{at}?\" with exactly two choices, \"Yes\" and \"No\". Only after Yes, call vidur_scout "
                                 f"with action 'on' and watch '{w['id']}'. He can also send /watches on {w['id']}."}
        if action in ("on", "off", "time"):
            values = {"on": action == "on"} if action != "time" else {"time": scout.parse_time(params.get("time"))}
            problem = scout.check_time(values["time"]) if action == "time" else None
            if problem:
                return {"result": problem}
            w = scout.change(settings, conn, watch, **values)
            return {"result": f"{w['id']}: {'on' if w['on'] else 'off'}, daily at {w['time']}" if w else
                    f"No watch called '{watch}'.", "watches": scout.list_text(settings, conn, now)}
        if action == "pick":
            return {"for_clipkaro": scout.clip(settings, conn, str(params.get("numbers") or watch), now),
                    "tell_owner": "Send him this exactly as it is: he pastes it into a Claude Code chat in his ClipKaro "
                                 "folder. You can't run ClipKaro yourself."}
        if action == "drop":
            w = scout.drop(settings, conn, watch)
            return {"result": f"Dropped {w['id']} {w['name']}." if w else
                    f"Can't drop '{watch}': Vidur's own watches (clips, news, jobs) can only be switched off."}
        return {"watches": scout.list_text(settings, conn, now)}
    except ValueError as e:
        return {"result": str(e)}
    finally:
        conn.close()


def tool_autodm_status(params):
    home, settings, conn = _open()
    try:
        word = str(params.get("name") or "").strip()
        name = autodm.find(settings, word, conn) if word else None
        if name:
            reply = autodm.status(settings, conn, name)
        elif not word or word.lower() in ("all", "every", "everything"):
            reply = autodm.overview(settings, conn)
        else:
            reply = autodm.unknown(settings, conn, word)
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Answer his question from this, with its numbers and times as they are. It only "
                                        "reads: it can't start, stop or send anything."}


def tool_autodm_stop(params):
    home, settings, conn = _open()
    try:
        reply = autodm.stop(settings, conn, str(params.get("name") or ""))
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


def tool_autodm_extend(params):
    home, settings, conn = _open()
    try:
        reply = autodm.extend_chat(settings, conn, str(params.get("name") or ""), params.get("hours") or 24)
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


START_REFUSED = "Send me the reel's link in your message and I'll start it."


def tool_autodm_start(params):
    link = str(params.get("link") or "").strip()
    code = autodm.shortcode(link)
    if not code or code not in heard():                 # only a reel he sent himself, in this message
        return {"reply": START_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        got = autodm.start_from_link(settings, conn, home, link, str(params.get("name") or ""))
    finally:
        conn.close()
    card = got.get("card")
    rest = buttons.deliver(settings, card) if card is not None and card.keys else got["text"]
    if not rest:
        return {"reply": f"{got['said']} The card with its buttons is in your chat.",
                "tell_owner": "The card with the buttons is already in his chat. Tell him this in one short line; if "
                             "it is waiting for his texts, say he can choose them there or send them as DM: … and "
                             "Reply: …. Don't repeat the card."}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is."}


TEXT_REFUSED = ("I can only use texts and links you wrote yourself. Send them in your message, like: DM: … Reply: … "
                "(or just the link).")


def tool_autodm_text(params):
    parts = {k: str(params.get(k) or "").strip().strip('"\u201c\u201d').strip() for k in ("dm", "reply", "link")}
    if not any(parts.values()):
        return {"reply": "Send me the texts like this: DM: … and Reply: …", "tell_owner": "Send him the reply as it is."}
    if any(v and not _in_heard(v) for v in parts.values()):     # his own words only, exactly as he wrote them
        return {"reply": TEXT_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        word = str(params.get("name") or "").strip()
        name = autodm.find(settings, word, conn) if word else None
        if name is None:
            reply = (autodm.unknown(settings, conn, word) if word else
                     f"Which auto-DM are these texts for? Yours: {autodm.names_line(settings, conn)}.")
        else:
            reply = autodm.set_texts(settings, conn, name, parts["dm"], parts["reply"], parts["link"])
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


FILL_REFUSED = ("I can only put your own words into a draft's gap. Send them in your message, like: "
                "/fill 10 getting the deploy key right took three tries")


def tool_fill(params):
    answer = str(params.get("answer") or "").strip().strip('"\u201c\u201d').strip()
    if not answer or not _in_heard(answer):             # his own words only, exactly as he wrote them
        return {"reply": FILL_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        raw = str(params.get("draft") or "").strip().lstrip("#")
        did = int(raw) if raw.isdigit() else writer.open_gap_draft(conn)
        if did is None:
            return {"reply": "No draft is waiting with a [gap] to fill. See /drafts.",
                    "tell_owner": "Send him the reply exactly as it is."}
        try:
            writer.fill(settings, conn, keys.KeyPool.from_env(settings, conn), did, answer)
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is."}
        card = buttons.draft_card(settings, conn, home, did)
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    if not rest:
        return {"reply": f"Draft #{did} now has your answer. Its new card, with Post and Skip, is in your chat.",
                "tell_owner": "The new draft card with its buttons is already in his chat. Tell him this in one short "
                             "line. Don't repeat the card. It is NOT posted: only his Post button or /post posts it."}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is. It is NOT posted."}


MAIL_REFUSED = ("Put the e-mail address in your message (typed, like name@company.com) and I'll write it. I only send "
                "to addresses you gave me yourself.")


def tool_mail(params):
    from vidur import mail
    to, cc = str(params.get("to") or "").strip(), params.get("cc") or ""
    said = heard().lower()
    wanted = mail.addresses(to) + mail.addresses(cc)
    if not mail.addresses(to) or any(a not in said for a in wanted):   # only addresses he typed, in this message
        return {"reply": MAIL_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        try:
            mid = mail.make(conn, to, str(params.get("subject") or ""), str(params.get("body") or ""), cc,
                            bool(params.get("attach_resume")))
        except mail.MailError as e:
            return {"reply": f"I couldn't make the e-mail: {e}.", "tell_owner": "Fix it and call vidur_mail again."}
        card = buttons.mail_card(conn, mid)
        connected = bool(mail.gmail_keys(settings)[0])
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    note = "" if connected else (" Your Gmail is not connected yet, so Send won't work until GMAIL_ADDRESS and "
                                 "GMAIL_APP_PASSWORD are on the server.")
    if not rest:
        return {"mail": mid, "sent": False,
                "reply": f"E-mail #{mid} is ready in your chat. Tap ✉ Send to send it, or tell me what to change.{note}",
                "tell_owner": "The e-mail card with Send and Skip is already in his chat. Tell him this in one short "
                             "line; don't repeat the e-mail. It is NOT sent: only his Send tap sends it. For a change "
                             "he asks for, call vidur_mail again with the new text: the new card replaces the old one."}
    return {"mail": mid, "sent": False, "reply": rest + ("\n" + note.strip() if note else ""),
            "tell_owner": "Send him the reply exactly as it is. It is NOT sent."}


def tool_linkedin_numbers(params):
    home, settings, conn = _open()
    try:
        path = linkedin_file.allowed(params.get("path"), home)
        if path is None:
            return {"result": "Vidur reads only an .xlsx file the owner sent in this chat (Hermes' document folder) or "
                              "one in Vidur's inbox folder.",
                    "tell_owner": "Ask him to send LinkedIn's analytics file (Analytics → Content → Export) here."}
        return {"result": linkedin_file.import_file(settings, conn, path),
                "note": "Show it to him as it is; add no number of your own."}
    finally:
        conn.close()


def tool_learn(params):
    home, settings, conn = _open()
    try:
        action = str(params.get("action") or "learned").strip().lower()
        if action == "add":
            r = learn.add_rule(conn, str(params.get("rule") or ""), params.get("place"), via="chat", waiting=True)
            return {"rule": r["id"], "place": r["place"], "text": r["text"], "on": False,
                    "tell_owner": f"Rule {r['id']} is saved but WAITS for his yes. Ask with the clarify tool, the "
                                 f"rule in one line exactly as saved and then \"Save this rule?\", with exactly two "
                                 f"choices, \"Yes\" and \"No\". Only after Yes call vidur_learn with action 'confirm' and "
                                 f"rule {r['id']}. He can also send /rule on {r['id']}."}
        if action in ("confirm", "drop"):
            n = int(params.get("rule") or 0) if str(params.get("rule") or "").isdigit() else 0
            got = learn.confirm(conn, n) if action == "confirm" else learn.drop(conn, n)
            return {"result": (f"Rule {n} {'is on' if action == 'confirm' else 'is dropped'}: {got['text']}" if got
                               else f"No rule {n}."), "rules": learn.rules_text(conn)}
        if action == "rules":
            return {"rules": learn.rules_text(conn)}
        return {"learned": learn.text(settings, conn),
                "note": "Vidur's own data. Use it as it is; add no number of your own."}
    except ValueError as e:
        return {"result": str(e)}
    finally:
        conn.close()


TOOLS = [
    ("vidur_today", tool_today, "Today's facts from Vidur's own data: the owner's channels' numbers, what is taking off in "
     "each niche (with links), this week's top ideas, coming releases. Use it for 'today's update', 'what's going "
     "on', 'aaj ka update', 'kya chal raha hai'.",
     {}),
    ("vidur_ideas", tool_ideas, "This week's video ideas with ratings for the owner's channels (ids like M11, G15, A12). "
     "Use it when he asks for ideas, or about one idea id.",
     {"channel": {"type": "string", "enum": ["allthings", "gamingthings", "animethings"],
                  "description": "Optional: one channel only"},
      "idea_id": {"type": "string", "description": "Optional: one idea's full card, for an id like G12"}}),
    ("vidur_pack", tool_pack, "The owner takes an idea: use it when he says 'accept G12', 'I'll take G12', 'pack for G12', "
     "'G12 liya', 'G12 le raha hoon', 'G12 banaunga', 'G12 ka pack' or 'G12 ka script'. Marks the idea as taken and "
     "makes its script pack (about half a minute). "
     "Do not write the script yourself: Claude Code writes it on his laptop from the pack.",
     {"idea_id": {"type": "string", "description": "The idea's id, like G12, M15 or A11"}}),
    ("vidur_numbers", tool_numbers, "The owner's own channels' private numbers, read-only: watch hours, Shorts views, "
     "subscribers gained and lost, where viewers come from, most watched videos.", {}),
    ("vidur_fill", tool_fill, "The owner answers a gap in one of his drafts: the part in square brackets that ends "
     "with a question mark, like [what was hard?] or [number?]. Use it when he tells you what goes in a draft's gap. "
     "Pass his answer copied exactly from his message, and the draft number if he gave one. Vidur rewrites the draft "
     "with his answer and sends him its new card. It is NOT posted: only his Post button or /post posts it.",
     {"answer": {"type": "string", "description": "His answer, copied exactly from his message"},
      "draft": {"type": "string", "description": "Optional: the draft's number, like 10"}}),
    ("vidur_mail", tool_mail, "Write an e-mail for the owner to send from his own Gmail. Use it only when he asks "
     "for an e-mail to someone and types their address in his message (copy the address exactly). Write the whole "
     "e-mail in his voice and in the language he asks for (English if he doesn't say): a greeting, the text, and a "
     "sign-off with his name. Use only facts he gave or that Vidur's data shows; for anything only he knows (a date, a "
     "number, a name) put a gap in square brackets, like [date of the interview?], and he fills it. Vidur shows him "
     "a card with To, Subject and the text, with Send and Skip buttons. It is NOT sent: only his Send tap sends it, "
     "and you cannot send it. For a change he asks for ('make it shorter'), call this again with the whole new text: "
     "the new card replaces the old one. Set attach_resume only when he asks for his resume or CV to go with it.",
     {"to": {"type": "string", "description": "The one address to send to, exactly as he typed it"},
      "subject": {"type": "string", "description": "The subject line"},
      "body": {"type": "string", "description": "The whole e-mail text, from the greeting to his name"},
      "cc": {"type": "string", "description": "Optional: addresses to copy, as he typed them, separated by commas"},
      "attach_resume": {"type": "boolean", "description": "Optional: attach his resume (only when he asks)"}}),
    ("vidur_linkedin_numbers", tool_linkedin_numbers, "Read LinkedIn's analytics file that the owner sent in this chat "
     "(an .xlsx he exported on LinkedIn: Analytics → Content → Export) and save each post's numbers on Vidur's "
     "LinkedIn drafts, so Vidur learns what works. Use it when he sends an .xlsx file from LinkedIn: pass the path "
     "the message says the file is saved at. Read-only: it posts and sends nothing.",
     {"path": {"type": "string", "description": "Where the file is saved, exactly as the message says"}}),
    ("vidur_draft", tool_draft, "Save a post for the owner's Telegram channel as a draft. It is NOT posted: only the owner's "
     "/post command posts. Use it when he asks you to write something for his Telegram channel. Never for LinkedIn: "
     "a LinkedIn draft is written with vidur_linkedin and changed with vidur_linkedin_edit.",
     {"text": {"type": "string", "description": "The post exactly as it should appear"}}),
    ("vidur_linkedin", tool_linkedin, "Write a LinkedIn post for the owner's own profile, in his voice, from his real "
     "work (his project work log, GitHub releases, his best videos), with a picture. It is only saved as a draft: "
     "only the owner's /post command posts. Use it for 'write something for LinkedIn', 'a LinkedIn post on ClipKaro', "
     "'LinkedIn ke liye kuch likho', and when he answers Vidur's 7 PM question about today's LinkedIn post with an "
     "idea (pass his idea as 'about'). Takes about a minute. Never write the LinkedIn post yourself.",
     {"about": {"type": "string", "description": "Optional: what it should be about, in the owner's words"}}),
    ("vidur_linkedin_edit", tool_linkedin_edit, "Change one of the owner's LinkedIn drafts when he asks: rewrite its "
     "words, make a new picture, or both ('remake this post', 'mention everything Vidur does', 'use a real image', "
     "'change the image', 'make it shorter', 'image badlo'). Vidur rewrites the post with his checks, makes the new "
     "picture by code (a real photo, or a list card with icons for a timeline or a list) and sends him the same "
     "draft's new card with Post and Skip. It is NOT posted: only his tap posts it. Pass 'change' with what he wants "
     "changed in the words, in his words; or 'text' with the whole post when he gave it or said yes to a version "
     "shown in this chat; and 'picture' when he asks for a new or different picture (what it should show, or 'new'). "
     "When he asks only about the picture, pass only 'picture': the words stay exactly as they are. Every picture "
     "has a photo behind it; pass picture 'plain' only when he asks for no image (like 'remove the image, make it "
     "plain'). Takes about a minute. Never write the post or the picture's code yourself, never send HTML or a post to copy.",
     {"draft": {"type": "string", "description": "The draft's number, like 21; empty for the newest LinkedIn draft"},
      "change": {"type": "string", "description": "Optional: what to change in the words, in the owner's words"},
      "text": {"type": "string", "description": "Optional: the whole new post, when he gave it or accepted it in "
                                                "this chat"},
      "picture": {"type": "string", "description": "Optional: what the new picture should show, like 'a timeline "
                                                   "of the releases with icons', 'a laptop with code behind the "
                                                   "words', 'new', or 'plain' only when he asks for no image"}}),
    ("vidur_business", tool_business, "The owner's business numbers: the scoreboard (last 7 days per channel, Instagram, "
     "GitHub), his weekly goals and how far along they are, and the monetisation tracker (both YouTube bars, the date "
     "at this pace, what 1 Feb 2027 needs a day). Use it for 'how am I doing', 'where are my goals', 'when will I "
     "monetise', 'hisaab do', 'monetise kab hoga'.",
     {}),
    ("vidur_goal", tool_goal, "Set or drop one of the owner's weekly goals when he asks. A counted goal is written "
     "'<channel>: <number> <shorts|long videos|streams> a week' or 'linkedin: <number> posts a week'.",
     {"goal": {"type": "string", "description": "The goal, like 'gaming: 5 shorts a week'"},
      "drop": {"type": "integer", "description": "Instead: the number of a goal to drop"}}),
    ("vidur_scout", tool_scout, "The owner's daily watches (the scout): Clip Scout (the last day's most-viewed videos that "
     "can be clipped, for his clipping channel), tech news, new jobs that match his skills, and keyword watches he "
     "asks for. Action 'show' with watch clips, news, jobs or W1 for 'today's clip videos', 'any tech news', 'any "
     "new jobs?'. Action 'add' when he asks for a daily list on something ('send me GTA 6 news every day at 9'): about "
     "= the search words, time = when; it stays off until he says yes. Also 'list', 'on', 'off', 'time', 'drop'.",
     {"action": {"type": "string", "enum": ["list", "show", "add", "on", "off", "time", "drop", "pick"]},
      "watch": {"type": "string", "description": "For show, on, off, time, drop: clips, news, jobs, or W1, W2 …"},
      "numbers": {"type": "string", "description": "For pick: the Clip Scout list's numbers he wants for ClipKaro, "
                                                   "like '3' or '3 7'"},
      "about": {"type": "string", "description": "For add: the words to search news for, like 'GTA 6'"},
      "name": {"type": "string", "description": "For add: optional short name"},
      "time": {"type": "string", "description": "For add or time: like 9am, 9:30pm or 21:00"}}),
    ("vidur_learn", tool_learn, "What Vidur has learned about the owner, and his rules. When he corrects Vidur's work ('this "
     "sounds like AI', 'don't write like this', 'don't send clips like these', 'ye AI jaisa laga', 'aisa mat likho'), "
     "save it as a rule with "
     "action 'add': rule = the lesson in his words, place = linkedin, script, news, clips, instagram (his taste for "
     "Vidur's Instagram posts: their words, pictures, looks) or all. It waits for his "
     "yes; after his yes call action 'confirm'. Action 'learned' shows what Vidur learned (ideas he takes, clips he "
     "picks, LinkedIn results); 'rules' lists his rules; 'drop' removes one.",
     {"action": {"type": "string", "enum": ["learned", "rules", "add", "confirm", "drop"]},
      "rule": {"type": "string", "description": "For add: the lesson in his words. For confirm or drop: the rule's number"},
      "place": {"type": "string", "enum": ["linkedin", "script", "news", "clips", "instagram", "all"],
                "description": "For add: where it applies"}}),
    ("vidur_autodm_status", tool_autodm_status, "See how the owner's Instagram auto-DMs are going: on or off, how many got "
     "the DM, failed or were skipped, whether Instagram's limit paused it and until when, the DMs sent in the last hour, "
     "and the last stop with its reason. Read-only. Use it whenever he asks if an auto-DM is working, how many got the "
     "DM, or why it stopped. name = one auto-DM (like oracle), or empty for all of them.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle; empty for all"}}),
    ("vidur_autodm_stop", tool_autodm_stop, "Stop one of the owner's named Instagram auto-DMs when he asks, like 'Oracle "
     "auto DM off', 'stop the oracle auto-DM' or 'oracle auto DM band karo'. It only stops: it sends nothing. "
     "name = the auto-DM's name (like oracle), its reel's link, or 'all' to stop every one. If he named none, call it "
     "with an empty name: it lists them and asks which.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle, or its reel's link; 'all' for "
                                                "every one"}}),
    ("vidur_instagram_edit", tool_instagram_edit, "Change one of the owner's Instagram posts (the ones Vidur makes for "
     "his accounts, shown on a preview card with Post now and Skip) when he asks: new words, a different or better "
     "picture, a background photo, a different look, text that fits, a carousel (slides) or one picture, or all of it "
     "('the h is cut off', 'no background image', 'same image again, use another', 'make the hook catchier', 'make it "
     "a carousel', 'just one picture', 'redo this post'). Vidur redraws it by code, "
     "puts it online and sends the same post's new preview card; with no tap it goes out at its time (an hour from "
     "now if that has passed), even a post he skipped. change = what he wants, in his words. draft = the post's number "
     "if he gave it or it is in the card he replied to ('post #28'); image = the path of the picture he replied to or "
     "sent, as shown in his message (like /home/…/.hermes/cache/images/img_….jpg), so the right post is found. Takes "
     "about a minute. Vidur's critic looks at the new card first and redraws a weak one; when his words say how all "
     "his posts should be ('use the whole space', 'always use the film's own pictures'), the lesson is kept for every "
     "post after, by itself. Memes (Vidur posts two a day per account by himself, since 1.12.0) change the same "
     "way: the meme writer makes that meme again with his words ('not funny', 'use a Hera Pheri template', 'shorter "
     "punchline'). Never write HTML or code for a picture, never say you can't make or change pictures.",
     {"change": {"type": "string", "description": "What to change, in the owner's words"},
      "draft": {"type": "string", "description": "Optional: the post's number, like 28"},
      "image": {"type": "string", "description": "Optional: the path of the picture he replied to or sent, from "
                                                 "his message"}}),
    ("vidur_make", tool_make, "Make a new Instagram post for one of the owner's accounts NOW, on what he names, on top "
     "of the day's plan: a news post (kind post), a meme (kind meme) or a GIF meme Reel (kind reel). Use it whenever "
     "he asks for a post, a meme or a reel on something ('make memes on ZeroLag in Bigg Boss', 'make a news post on "
     "the GTA 6 trailer', 'ek aur post daalo iss pe', 'iss trend pe meme banao'), even while Vidur's own memes are "
     "paused. Vidur searches the web for the topic, writes it with all his checks, draws it, and sends the real card "
     "to his chat in 2 to 5 minutes: it waits for his Post or Skip tap (with 'at', it goes out at that time unless he "
     "taps Skip; a Reel always waits for Approve or Add music). account = the account he named or the one the topic "
     "fits: allthings for films, series and Indian pop culture, gamingthings for gaming, tech, phones and software. "
     "For several memes, call it once per meme. Never write the post or meme yourself and never answer with ideas "
     "instead: this tool makes the real thing.",
     {"kind": {"type": "string", "enum": ["post", "meme", "reel"]},
      "account": {"type": "string", "description": "allthings or gamingthings (or the account's name he used)"},
      "topic": {"type": "string", "description": "What it is about, in his words with the key names, like 'ZeroLag "
                                                 "(Arjun Rao) in Bigg Boss 20'"},
      "at": {"type": "string", "description": "Optional: when it goes out unless he taps Skip, like 8pm; empty = it "
                                              "waits for his tap"}}),
    ("vidur_settings", tool_settings, "See or change how Vidur works, when the owner asks in his message: the number "
     "and times of news posts per account (instagram.posts.accounts.<account>.times: one more time = one more post a "
     "day), posts or memes on an account on or off, meme times and counts, the GIF Reel time, the daily watches (clips, "
     "news, jobs: on, time, how many), YouTube comment replies (on, limits), the LinkedIn card time, alerts, his sleep "
     "hours, what Vidur calls him, the post signature. Action 'show' with setting = a name or a group (like "
     "instagram.posts.accounts.gamingthings) shows the values, or with no setting lists what can change; 'change' "
     "sets one (setting = its dotted name, value = the new value: a list like [\"10:00\", \"15:00\"] for times, true or "
     "false for on, a number); 'undo' takes back the last change. Show first when unsure of a name or of the current "
     "value. The AI models, keys, service limits and the server can't be changed.",
     {"action": {"type": "string", "enum": ["show", "change", "undo"]},
      "setting": {"type": "string", "description": "The setting's dotted name, like "
                                                   "instagram.posts.accounts.allthings.times"},
      "value": {"type": "string", "description": "For change: the new value, like [\"10:00\", \"15:00\", \"20:00\", "
                                                 "\"22:00\"], true, false or 5"}}),
    ("vidur_jobs", tool_jobs, "Vidur's timed jobs on the server (the morning brief, the 9 AM daily report, hot alerts, "
     "the weekly plan, the Sunday review, the health card, the 72-hour video check, posting, memes, the scout's "
     "watches, Instagram comments, auto-DMs, YouTube replies, collecting data). Action 'list' shows them and when "
     "they run; 'run' runs one now ('send me the brief again', 'run the daily report now'); 'pause' and 'resume' stop "
     "or restart one; 'time' moves a once-a-day job to another time (time = like 8:30am). Use it when he asks for "
     "any of these. Pausing posting stops every post going out.",
     {"action": {"type": "string", "enum": ["list", "run", "pause", "resume", "time"]},
      "job": {"type": "string", "description": "The job: brief, daily, alerts, week, review, health, videocheck, "
                                               "publish, memes, scout, social, autodm, ytreplies, collect"},
      "time": {"type": "string", "description": "For time: the new time, like 8:30am or 20:00"}}),
    ("vidur_command", tool_command, "Run one of Vidur's own commands on the server and read its output, the same ones "
     "Claude Code runs over SSH. Use it for anything about Vidur's work that no other tool covers, before ever "
     "saying you can't. Commands: status (what is set up, limits used today), ideas [channel], numbers, daily, score "
     "[channel], monetise, goals, review, timing [channel] (when to post), audit [channel], comments [channel], "
     "hitrate, alerts (what is hot now), title \"<title>\" (check a title), learned, rule, scout [clips|news|jobs], "
     "watch list, memes status | memes moments (trending moments) | memes bank | memes library find films|gaming <a "
     "joke idea> (which meme templates fit), ytreplies [status], brief, week, pack G12, goal \"<goal>\". "
     "command = the command and its words, like 'timing gaming' or 'memes moments'.",
     {"command": {"type": "string", "description": "The command with its words, like 'memes moments'"}}),
    ("vidur_wish", tool_wish, "Note something the owner asked for that none of Vidur's tools can do yet, so it is "
     "built in the next update (Claude Code reads this list). Use it only after checking every other tool; then tell "
     "him in one line that it's noted, and do the nearest thing a tool can do. what = his request in his words; "
     "missing = what Vidur would need.",
     {"what": {"type": "string", "description": "What he asked for, in his words"},
      "missing": {"type": "string", "description": "Optional: what Vidur would need to do it"}}),
    ("vidur_autodm_extend", tool_autodm_extend, "Give one of the owner's named Instagram auto-DMs more time when he "
     "asks, like 'keep the oracle auto DM one more day', 'run oracle 2 more days' or 'oracle auto DM ek din aur "
     "chalao' (the same as the +12 hours / +1 day / +2 days buttons). hours = how much longer: 24 for a day (the "
     "default), 48 for two days, up to 720. One that already ended or was stopped is switched on again for that long. "
     "name = the auto-DM's name (like oracle) or its reel's link; empty if he named none (it asks which). It only "
     "changes the end time: it sends nothing.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle, or its reel's link"},
      "hours": {"type": "integer", "description": "How many more hours: 24 = one day (default), 48 = two days"}}),
    ("vidur_autodm_start", tool_autodm_start, "Start an Instagram auto-DM on one of the owner's reels when he sends the "
     "reel's link and asks, like 'auto DM this reel <link>' or 'is reel pe auto DM laga do <link>'. link = the link "
     "exactly as he sent it; name = optional, one word he gave (like oracle). It works only when the link is in his "
     "own message. Vidur finds the account, reads the caption's keyword, suggests the DM and public reply, switches "
     "it on and sends him a card with buttons to choose the texts. Never call it for a link from anywhere else.",
     {"link": {"type": "string", "description": "The reel's link, exactly as the owner sent it"},
      "name": {"type": "string", "description": "Optional: a one-word name he gave, like oracle"}}),
    ("vidur_autodm_text", tool_autodm_text, "Set the texts of one of the owner's running Instagram auto-DMs when he writes "
     "them himself, like 'DM: Here is the guide … Reply: Sent you a DM!', or sends the link for its suggested DM "
     "('use the suggested one, link is https://…', or just the link). Copy his words exactly: dm = the DM text, "
     "reply = the public reply under each comment that asks, link = his link (it replaces [your link] in the "
     "suggested DM). name = the auto-DM's name. It works only when these are in his own message.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle"},
      "dm": {"type": "string", "description": "Optional: the DM text, exactly as he wrote it"},
      "reply": {"type": "string", "description": "Optional: the public reply, exactly as he wrote it"},
      "link": {"type": "string", "description": "Optional: his link for the suggested DM, exactly as he sent it"}}),
]


# --- commands (code only; the AI is not involved) -------------------------------------------------------------

# Chat apps, where anyone could write to the bot: there only the owner's own account counts.
# Anything else (Hermes' command line on the server, the dashboard) can only be reached by the owner.
CHAT_PLATFORMS = frozenset("""telegram discord whatsapp slack signal matrix email sms teams google_chat qqbot irc
mattermost line wechat""".split())


def _platform(source) -> str:
    value = getattr(source, "platform", "") if source is not None else ""
    value = getattr(value, "value", value)              # an enum in some Hermes versions
    return str(value or "").lower().rsplit(".", 1)[-1]


def _from_owner(source) -> bool:
    platform = _platform(source)
    if platform not in CHAT_PLATFORMS:
        return True
    ok = str(getattr(source, "user_id", "") or "") in _owner_ids()
    log.info("vidur: command from %s, owner=%s", platform, ok)
    return ok


def _with_buttons(card, source, settings):
    """A reply with buttons: in his Telegram chat Vidur sends it himself (Hermes can't put buttons under a command's
    reply) and Hermes sends nothing; anywhere else, or if that fails, the same text goes back to Hermes."""
    chat = getattr(source, "chat_id", None) if source is not None else None
    if not card.keys or _platform(source) != "telegram" or not chat:
        return card.plain()
    try:
        buttons.send(telegram.token(settings), str(chat), card)
        return None
    except buttons.Unsent as e:
        return e.rest
    except (telegram.SendError, OSError) as e:
        log.warning("vidur: card with buttons not sent, sending it plain: %s", e)
        return card.plain()


def _command(fn, needs_owner: bool = True):
    def handler(raw_args: str = "", source=None, **kwargs):
        if needs_owner and not _from_owner(source):
            return "Only the owner can do that."
        home, settings, conn = _open()
        try:
            got = fn(settings, conn, home, (raw_args or "").strip())
            return _with_buttons(got, source, settings) if isinstance(got, buttons.Card) else got
        except drafts.DraftError as e:
            return str(e)
        except Exception as e:
            log.warning("vidur: command failed: %s", e)
            return keys.scrub(f"That didn't work: {type(e).__name__}: {e}")[:300]
        finally:
            conn.close()
    return handler


def cmd_drafts(settings, conn, home, arg):
    if arg:
        return buttons.draft_card(settings, conn, home, arg)
    return buttons.queue_card(settings, conn)


def cmd_post(settings, conn, home, arg):
    if not arg:
        return "Which draft? /post N (see /drafts). LinkedIn at a time: /post N 5pm"
    draft_id, _, when = arg.partition(" ")
    return drafts.post(conn, settings, draft_id, when=when.strip() or None, home=home)


def cmd_fill(settings, conn, home, arg):
    """/fill N <his words>: his answer to draft N's [gap?]. /fill <his words>: the newest draft with a gap."""
    first, _, rest = (arg or "").strip().partition(" ")
    if first.lstrip("#").isdigit():
        did, answer = int(first.lstrip("#")), rest
    else:
        did, answer = writer.open_gap_draft(conn), arg or ""
        if did is None:
            return "No draft is waiting with a [gap] to fill. See /drafts."
    if not answer.strip():
        return f"Write your answer after the number: /fill {did} <what goes in the gap>"
    _say(f"Putting your answer into draft #{did}...")
    writer.fill(settings, conn, keys.KeyPool.from_env(settings, conn), did, answer)
    return buttons.draft_card(settings, conn, home, did)


def cmd_linkedin(settings, conn, home, arg):
    _say("Writing the LinkedIn draft (about a minute)...")
    pool = keys.KeyPool.from_env(settings, conn)
    got = writer.write(settings, conn, pool, home, arg or None)
    return buttons.draft_card(settings, conn, home, got["id"])


# Where Hermes keeps the photos sent to the bot (the newer folder, and the older one some installs still use).
IMAGE_DIRS = ("cache/images", "image_cache")
IMAGE_MINUTES = 60


def newest_image(hermes: Path, now: float, minutes: int = IMAGE_MINUTES) -> Path | None:
    found = [f for d in IMAGE_DIRS if (hermes / d).is_dir() for f in (hermes / d).iterdir()
             if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
             and now - f.stat().st_mtime <= minutes * 60]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def cmd_image(settings, conn, home, arg):
    if not arg:
        return "Which draft? Send the screenshot first, then: /photo N"
    d = drafts.get(conn, arg)
    if (d.get("target") or "telegram") != "linkedin":
        return f"Draft #{d['id']} is for Telegram; a picture goes only on LinkedIn drafts."
    shot = newest_image(Path(home).parent, time.time())
    if shot is None:
        return (f"No photo came in the last {IMAGE_MINUTES} minutes. Send the screenshot as a photo, then "
                f"/photo {d['id']}")
    keep = Path(home) / "out" / "linkedin" / f"shot-{d['id']}-{int(time.time())}{shot.suffix.lower()}"
    keep.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(shot, keep)                  # Hermes clears its own cache; the draft keeps its copy
    drafts.attach(conn, d["id"], str(keep))
    card = buttons.draft_card(settings, conn, home, d["id"])
    card.text = "Picture changed.\n\n" + card.text
    return card


def cmd_result(settings, conn, home, arg):
    draft_id, _, rest = arg.partition(" ")
    if not draft_id or not rest.strip():
        return "Send it like this: /result 7 1200 views 35 likes 4 comments (the numbers under the LinkedIn post)"
    return drafts.record_result(conn, draft_id, rest)


def cmd_linkedin_numbers(settings, conn, home, arg):
    return linkedin_file.command(settings, conn, home)


def cmd_skip(settings, conn, home, arg):
    if not arg:
        return "Which draft? /skip N (see /drafts)."
    return drafts.skip(conn, arg)


def cmd_ideas(settings, conn, home, arg):
    channel = None
    if arg:
        channel = cards.which_channel(settings, conn, arg)
        if channel is None:
            names = ", ".join(c["niche"] for c in settings.channels("own"))
            return f"I don't know which channel '{arg}' is. Write it like this: /ideas gaming (or: {names})."
    return buttons.ideas_card(settings, conn, channel)


def cmd_idea(settings, conn, home, arg):
    if not arg:
        return "Which idea? /idea G12 (list: /ideas)."
    try:
        return buttons.idea_card(settings, conn, arg)
    except ValueError as e:
        return str(e)


def cmd_pack(settings, conn, home, arg):
    if not arg:
        return "Which idea? /pack G12 (list: /ideas)."
    if ideas.get(conn, arg) is None:
        return f"There is no idea called '{arg}'. List: /ideas"
    _say(f"Making the pack for {arg.upper()} (about half a minute)...")
    try:
        return make_pack(settings, conn, home, arg, via="command")
    except ValueError as e:
        return str(e)


def cmd_titlecheck(settings, conn, home, arg):
    if not arg:
        return ("Which title? Write it like this: /titlecheck GTA 6 ka naya leak // Vice City map | MAP LEAK\n"
                "(after | comes the thumbnail text. To name the channel, put it first: /titlecheck gaming: <title>)")
    try:
        return titles.message(settings, titles.check(settings, conn, arg))
    except ValueError as e:
        return str(e)


def cmd_alerts(settings, conn, home, arg):
    word = arg.lower()
    if word in ("off", "band", "stop"):
        alerts.switch(conn, False)
        return "Alerts off. To turn them back on: /alerts on (the morning brief keeps coming)."
    if word in ("on", "chalu", "start"):
        alerts.switch(conn, True)
        return "Alerts on: 7 AM with the brief, 2 PM and 8 PM, only when something is hot."
    return alerts.status(settings, conn)


def _channel_or_all(settings, conn, arg, command):
    """(the channel a word names, or None for all; an error reply or None)."""
    if not arg:
        return None, None
    channel = cards.which_channel(settings, conn, arg)
    if channel is None:
        names = ", ".join(c["niche"] for c in settings.channels("own"))
        return None, f"I don't know which channel '{arg}' is. Write it like this: /{command} gaming (or: {names})."
    return channel, None


def cmd_studio(settings, conn, home, arg):
    """/studio <channel> <number>: what Studio's Earn page shows, once a week, next to Vidur's own count."""
    word, _, rest = (arg or "").strip().partition(" ")
    if not word:
        names = ", ".join(c["niche"] for c in settings.channels("own"))
        return ("Send what Studio's Earn page shows for one channel: /studio gaming 12 lakh shorts, or /studio movies "
                f"812 hours ({names}).")
    channel, problem = _channel_or_all(settings, conn, word, "studio")
    return problem or monetise.save_studio(settings, conn, channel, rest)


def cmd_ytreplies(settings, conn, home, arg):
    """/ytreplies: the replies to comments on his videos; /ytreplies off gaming, /ytreplies on gaming."""
    from vidur.publish import ytreplies
    return ytreplies.command(settings, conn, arg, int(time.time()))


def cmd_week(settings, conn, home, arg):
    _say("Making the week's plan (a minute or two)...")
    pool = keys.KeyPool.from_env(settings, conn)
    return week.message(week.build(settings, conn, pool, home, say=_say))


def cmd_audit(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "audit")
    return problem or audit.text(settings, conn, channel=channel)


def cmd_comments(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "comments")
    return problem or comments.text(settings, conn, channel=channel)


def cmd_hitrate(settings, conn, home, arg):
    return hitrate.text(settings, conn)


_CTX = None


def _say(text: str) -> None:
    """A quick 'working on it' line in the chat while a slow command runs. Never stops the command."""
    try:
        if _CTX is not None and hasattr(_CTX, "post_message"):
            _CTX.post_message(text)
    except Exception:
        pass


def cmd_daily(settings, conn, home, arg):
    return daily.text(settings, conn, use_ai=False)


def cmd_score(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "score")
    return problem or scoreboard.text(settings, conn, channel_only=channel)


def cmd_monetise(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "monetise")
    return problem or monetise.text(settings, conn, channel_only=channel)


def cmd_goals(settings, conn, home, arg):
    return goals.text(settings, conn)


def cmd_goal(settings, conn, home, arg):
    return goals.command(settings, conn, arg)


def cmd_review(settings, conn, home, arg):
    return review.text(settings, conn, use_ai=False)


def _scout_list(which):
    def cmd(settings, conn, home, arg):
        now, new = int(time.time()), arg.lower() in ("new", "naya", "nayi", "fresh")
        if which == "clips" and (new or not scout.ran_today(settings, conn, which, now)):
            _say("Clip Scout is looking, one minute…")
        text = scout.show(settings, conn, keys.KeyPool.from_env(settings, conn), home, which, now, new=new)
        if which in ("clips", "jobs"):
            return (buttons.clips_card if which == "clips" else buttons.jobs_card)(conn, text)
        return text
    return cmd


def cmd_applied(settings, conn, home, arg):
    from vidur.scout import apply
    if (arg or "").strip().lower().startswith("reply"):
        return apply.reply_command(settings, conn, arg)
    return apply.applied_text(settings, conn)


def cmd_watches(settings, conn, home, arg):
    return scout.command(settings, conn, keys.KeyPool.from_env(settings, conn), home, arg, int(time.time()))


def cmd_clip(settings, conn, home, arg):
    return scout.clip(settings, conn, arg, int(time.time()))


def cmd_rule(settings, conn, home, arg):
    return learn.command(conn, arg)


def cmd_learned(settings, conn, home, arg):
    return learn.text(settings, conn)


def cmd_autodm(settings, conn, home, arg):
    """The Instagram auto-DMs, by name: the list with buttons, one's status, /autodm NAME on · /autodm NAME off, and
    /autodm <reel link> (starts one) · /autodm off <reel link> (code only). On or off without a name never guesses,
    even when there is only one."""
    now = int(time.time())
    link = next((w for w in (arg or "").split() if autodm.shortcode(w)), None)
    if link:
        rest = [w.lower() for w in (arg or "").split() if w != link]
        if any(w in ("off", "stop") for w in rest):
            return autodm.stop(settings, conn, link, now)
        got = autodm.start_from_link(settings, conn, home, link, next((w for w in rest if w != "on"), ""), now)
        return got["card"] or got["text"]
    words = (arg or "").strip().lower().split()
    action = next((w for w in words if w in ("on", "off")), None)
    rest = [w for w in words if w not in ("on", "off")]
    if len(words) - len(rest) > 1 or len(rest) > 1:
        return "Use /autodm to see them, /autodm oracle to see one, /autodm oracle on or /autodm oracle off."
    if not rest:
        return autodm.which_one(settings, conn, action) if action else autodm.overview_card(settings, conn, now)
    if action == "off":
        return autodm.stop(settings, conn, rest[0], now)
    name = autodm.find(settings, rest[0], conn)
    if name is None:
        if action == "on" and rest[0] == "all":
            return "Switch each auto-DM on by its name: " + autodm.which_one(settings, conn, "on")
        return autodm.unknown(settings, conn, rest[0])
    return autodm.start(settings, conn, name, now) if action == "on" else autodm.status(settings, conn, name, now)


def cmd_brief(settings, conn, home, arg):
    pool = keys.KeyPool.from_env(settings, conn)
    found: dict = {}
    text = report.morning(settings, conn, pool, home, use_ai=False, found=found)
    return buttons.brief_card(conn, text, found)


# Every hint is written as optional ("[N]", never "<N>"): Hermes leaves a command whose hint starts with "<" out of
# Telegram's "/" menu. Sent without a value, each command only asks which one, so tapping it in the menu is safe.
COMMANDS = [
    ("drafts", cmd_drafts, "Drafts waiting for you; /drafts N shows one exactly as it will go out", "[N]"),
    ("post", cmd_post, "Post draft N (Telegram channel or LinkedIn); /post N 5pm posts it at 5 PM", "[N] [time]"),
    ("skip", cmd_skip, "Drop draft N", "[N]"),
    ("fill", cmd_fill, "Your answer to a draft's [gap]: /fill N <your words>; Vidur rewrites it and shows it again",
     "[N] [your words]"),
    ("linkedin", cmd_linkedin, "Write a LinkedIn draft in your voice, with a picture; /linkedin <about what>",
     "[about]"),
    ("photo", cmd_image, "Put the screenshot you just sent on LinkedIn draft N", "[N]"),
    ("result", cmd_result, "A LinkedIn post's numbers: /result N 1200 views 35 likes 4 comments", "[N numbers]"),
    ("linkedin_numbers", cmd_linkedin_numbers, "Read LinkedIn's analytics file you sent (Analytics → Content → "
     "Export): every post's numbers at once", ""),
    ("brief", cmd_brief, "Today's update now, from Vidur's own data", ""),
    ("daily", cmd_daily, "Yesterday on each channel, the pace to monetise by 1 Feb, today's work (also at 9 AM)", ""),
    ("ideas", cmd_ideas, "This week's ideas; /ideas gaming for one channel with reasons", "[channel]"),
    ("idea", cmd_idea, "One idea in full: /idea G12", "[id]"),
    ("pack", cmd_pack, "Take an idea and make its script pack: /pack G12", "[id]"),
    ("alerts", cmd_alerts, "Hot alerts: today's, and /alerts off or /alerts on", "[on|off]"),
    ("titlecheck", cmd_titlecheck, "Check a title and thumbnail text: /titlecheck <title> | <thumbnail>",
     "[title | thumbnail]"),
    ("week", cmd_week, "The plan for the next 7 days, as a file (it also comes every Saturday at 7 PM)", ""),
    ("audit", cmd_audit, "Each channel's last 28 days, ending in one fix; /audit gaming for one", "[channel]"),
    ("comments", cmd_comments, "What viewers asked for, corrected and asked in your comments", "[channel]"),
    ("ytreplies", cmd_ytreplies, "Vidur's replies to your YouTube comments: the last day, the last replies; "
     "/ytreplies off gaming", "[on|off channel]"),
    ("hitrate", cmd_hitrate, "Did the ideas you took become videos, and did they hit", ""),
    ("score", cmd_score, "The scoreboard: the last 7 days per channel, Instagram, GitHub", "[channel]"),
    ("monetise", cmd_monetise, "YouTube's bars per channel (by 31 Jan, from 1 Feb, fan funding), the date at this "
     "pace", "[channel]"),
    ("studio", cmd_studio, "What Studio's Earn page shows, once a week: /studio gaming 12 lakh shorts",
     "[channel number]"),
    ("goals", cmd_goals, "This week's goals and how far along they are", ""),
    ("target", cmd_goal, "Set a goal: /target gaming: 5 shorts a week · /target drop N", "[goal]"),
    ("weekreview", cmd_review, "The business review of the week that ended (also every Sunday at 10 AM)", ""),
    ("clips", _scout_list("clips"), "Clip Scout: the last day's most-viewed clippable videos; /clips new for a new list",
     "[new]"),
    ("news", _scout_list("news"), "Tech news that matters to you; /news new for what came after the last list", "[new]"),
    ("jobs", _scout_list("jobs"), "New jobs for you: applied by e-mail where the ad allows, the rest ready to apply; "
     "/jobs new for a new look", "[new]"),
    ("applied", cmd_applied, "The jobs you applied to in the last 14 days and your reply rate; /applied reply 12 "
                             "when one replied", "[reply N]"),
    ("watches", cmd_watches, "Your daily watches: /watches on|off|time X, /watches add GTA 6 9am, /watches W1",
     "[W1|on|off|time|add|drop]"),
    ("clip", cmd_clip, "Hand Clip Scout's video N to ClipKaro: /clip 3 (or /clip 3 7)", "[N]"),
    ("rule", cmd_rule, "Your rules for Vidur: /rule linkedin: never use the word 'journey' · /rule drop N", "[place: rule]"),
    ("learned", cmd_learned, "What Vidur has learned about you: your rules, ideas, clips, LinkedIn results", ""),
    ("autodm", cmd_autodm, "Instagram auto-DMs: how they are going; /autodm <reel link> starts one · /autodm oracle "
     "off", "[name|reel link] [on|off]"),
]


REQUIRED = {"vidur_draft": ["text"], "vidur_pack": ["idea_id"], "vidur_scout": ["action"], "vidur_learn": ["action"],
            "vidur_autodm_start": ["link"], "vidur_autodm_text": ["name"], "vidur_fill": ["answer"],
            "vidur_instagram_edit": ["change"], "vidur_wish": ["what"],
            "vidur_mail": ["to", "subject", "body"], "vidur_linkedin_numbers": ["path"],
            "vidur_make": ["kind", "account", "topic"], "vidur_settings": ["action"], "vidur_jobs": ["action"],
            "vidur_command": ["command"]}


# --- buttons (code only; the AI is not involved) -------------------------------------------------------------

_TASKS: set = set()                     # taps being worked on, kept so they aren't dropped half-way


def _tap(user: str, chat: str, message_id, query_id: str, data: str, rows) -> None:
    """One button tap, off Hermes' event loop. Only the owner's taps count."""
    buttons.handle(_open, user in _owner_ids(), chat, message_id, query_id, data, rows)


async def on_tap(update, context=None) -> None:
    """Telegram calls this for a tap on one of Vidur's buttons ("vd:…"). The work runs in a thread, so Hermes keeps
    reading messages meanwhile (making a pack takes half a minute)."""
    q = getattr(update, "callback_query", None)
    if q is None:
        return
    msg = getattr(q, "message", None)
    board = getattr(getattr(msg, "reply_markup", None), "inline_keyboard", None) or ()
    rows = [[(b.text, getattr(b, "callback_data", None) or "") for b in row] for row in board]
    user = str(getattr(getattr(q, "from_user", None), "id", "") or "")
    task = asyncio.get_running_loop().create_task(asyncio.to_thread(
        _tap, user, str(getattr(msg, "chat_id", "") or ""), getattr(msg, "message_id", None), q.id, q.data or "", rows))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def telegram_buttons(application, adapter=None) -> None:
    """Hermes hands over its Telegram app: Vidur listens only to taps on his own buttons ("vd:…"), so Hermes' own
    buttons (approvals, clarify, pickers) keep working."""
    from telegram.ext import CallbackQueryHandler
    application.add_handler(CallbackQueryHandler(on_tap, pattern=r"^vd:"))


def register(ctx):
    global _CTX
    _CTX = ctx
    for name, fn, description, props in TOOLS:
        ctx.register_tool(name=name, toolset="vidur", handler=_tool(fn), schema={
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": REQUIRED.get(name, [])}})
    for name, fn, description, hint in COMMANDS:
        ctx.register_command(name, _command(fn), description=description, args_hint=hint)
    ctx.register_hook("pre_tool_call", guard)
    ctx.register_hook("pre_llm_call", before_reply)
    if hasattr(ctx, "register_telegram_handler"):
        ctx.register_telegram_handler(telegram_buttons)

"""The plugin as Hermes loads it: its tools, its commands (owner only), its guard, and the voice-note fix."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from vidur import db, net, voice
from vidur.publish import drafts

from .helpers import NOW, OWN, Base, fake_groq, seed_niche

ROOT = Path(__file__).resolve().parent.parent
# Names Hermes v0.23.5 already uses (its commands and their aliases, read from hermes_cli/commands.py on 4 Dec 2026).
# scripts/deploy.sh checks the real list on the server too.
HERMES_OWN = frozenset("""agents approvals approve autoprune battery bg blueprint bp branch browser btw bundles busy clear
codex-runtime codex_runtime commands compact compose compress config context copy cron ctx curator debug deny diff
discard egress exit export fast focus footer fork gateway generate-pet goal handoff hatch hb heartbeat help history
image import indicator init insights journey kanban learn learning login loop memory memory-graph moa model new
palette paste pause personality pet plan platform platforms plugins proactive profile prompt q queue quit reasoning
redraw refine reload reload-mcp reload-skills reload_mcp reload_skills reset restart resume retry review rewind
rollback s save sb sessions set-home sethome skills skin snap snapshot start status statusbar steer stop subgoal
subscription suggest suggestions tasks timestamps title tools toolsets topic topup ts undo update upgrade usage v
verbose version voice wake whoami worktree yolo""".split())


def load_plugin():
    spec = importlib.util.spec_from_file_location("hermes_plugins.vidur_test", ROOT / "plugin" / "__init__.py",
                                                  submodule_search_locations=[str(ROOT / "plugin")])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Ctx:
    def __init__(self):
        self.tools, self.commands, self.hooks, self.hints = {}, {}, {}, {}
        self.posted = []

    def post_message(self, text):
        self.posted.append(text)

    def register_tool(self, name, toolset, handler, schema):
        self.tools[name] = (toolset, handler, schema)

    def register_command(self, name, handler, description="", args_hint=""):
        self.commands[name] = handler
        self.hints[name] = args_hint

    def register_hook(self, name, callback):
        self.hooks[name] = callback

    def register_telegram_handler(self, factory):
        self.telegram = factory


class PluginHome(Base):
    """A pretend Hermes home folder with the plugin registered."""

    def setUp(self):
        super().setUp()
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root))
        self.home = root / ".hermes" / "vidur"             # laid out like the server: Hermes' folder around Vidur's
        self.home.mkdir(parents=True)
        (self.home / "vidur.yaml").write_text(
            "content:\n  channels:\n    - {name: Riya Cooks, youtube: %s, niche: cooking}\n"
            "publish: {telegram_channel: \"@riyacooks\", telegram_channel_name: Riya}\n" % OWN)
        (self.home / "keys.env").write_text("TELEGRAM_ALLOWED_USERS=111\nTELEGRAM_BOT_TOKEN=9:FAKEFAKEFAKEFAKE\n"
                                            "GROQ_API_KEY=gsk_FAKEfakeFAKEfake0001\n")
        os.environ["VIDUR_HOME"] = str(self.home)
        os.environ["VIDUR_KEYS_FILE"] = str(self.home / "keys.env")
        os.environ["TELEGRAM_ALLOWED_USERS"] = "111"
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("VIDUR_HOME", "VIDUR_KEYS_FILE", "TELEGRAM_ALLOWED_USERS")])
        conn = db.connect(self.home / "vidur.db")
        seed_niche(conn)
        conn.close()
        self.plugin = load_plugin()
        self.ctx = Ctx()
        self.plugin.register(self.ctx)

    def tool(self, name, **params):
        return json.loads(self.ctx.tools[name][1](params))

    def command(self, name, arg="", user="111", platform="telegram", chat=None):
        source = SimpleNamespace(user_id=user, platform=platform, **({"chat_id": chat} if chat else {}))
        return self.ctx.commands[name](arg, source=source)


class Plugin(PluginHome):
    def test_what_hermes_gets(self):
        self.assertEqual(sorted(self.ctx.tools), ["vidur_autodm_start", "vidur_autodm_status", "vidur_autodm_stop",
                                                  "vidur_autodm_text", "vidur_business", "vidur_draft", "vidur_fill", "vidur_goal",
                                                  "vidur_ideas", "vidur_learn", "vidur_linkedin", "vidur_mail", "vidur_numbers",
                                                  "vidur_pack", "vidur_scout", "vidur_today"])
        self.assertEqual({t[0] for t in self.ctx.tools.values()}, {"vidur"})
        self.assertEqual(sorted(self.ctx.commands), ["alerts", "applied", "audit", "autodm", "brief", "clip", "clips", "comments",
                                                     "daily", "drafts", "fill", "goals", "hitrate", "idea", "ideas", "jobs",
                                                     "learned", "linkedin", "monetise", "news", "pack", "photo", "post",
                                                     "result", "rule", "score", "skip", "target", "titlecheck",
                                                     "watches", "week", "weekreview"])
        self.assertFalse(set(self.ctx.commands) & HERMES_OWN, "Hermes skips a plugin command that has one of its names")
        self.assertEqual(self.ctx.tools["vidur_pack"][2]["parameters"]["required"], ["idea_id"])
        self.assertEqual(sorted(self.ctx.hooks), ["pre_llm_call", "pre_tool_call"])
        self.assertNotIn("post", " ".join(self.ctx.tools), "there is no posting tool for the AI")

    def test_the_guard(self):
        guard = self.ctx.hooks["pre_tool_call"]
        for name, args in (("terminal", {"command": "cat ~/.hermes/.env"}), ("execute_code", {}), ("read_file", {}),
                           ("browser_exec", {}), ("send_message", {"target": "@riyacooks"}),
                           ("tool_call", {"name": "terminal", "arguments": {}}),
                           ("tool_call", {"name": "browser_navigate"})):
            self.assertEqual(guard(tool_name=name, args=args)["action"], "block", name)
        for name in ("web_search", "memory", "cronjob", "vidur_draft", "clarify", "session_search"):
            self.assertIsNone(guard(tool_name=name, args={}), name)
        class Unreadable:
            def __str__(self):
                raise ValueError("can't read")
        self.assertEqual(guard(tool_name="tool_call", args=Unreadable())["action"], "block", "when in doubt, block")

    def test_tools_answer_and_the_draft_tool_cannot_post(self):
        self.assertTrue(self.tool("vidur_today")["brief"].startswith("Vidur · morning update"))
        self.assertIn("Ratings: UNTESTED", self.tool("vidur_ideas")["ideas"])
        self.assertIn("Not connected", self.tool("vidur_numbers")["numbers"])
        got = self.tool("vidur_draft", text="Aaj ka post")
        self.assertEqual((got["draft"], got["posted"]), (1, False))
        self.assertIn("You cannot post it", got["tell_owner"])
        self.assertIn("Aaj ka post\n\n- Vidur (AI Advisor)\n\n", self.command("drafts", "1"),
                      "a post Vidur writes carries his signature (this owner has no call_me)")
        self.assertFalse(self.tool("vidur_draft", text="  ")["ok"])
        self.assertEqual(self.net.calls, [], "no tool reached the internet")

    def test_commands_only_for_the_owner(self):
        self.tool("vidur_draft", text="Aaj ka post")
        self.assertEqual(self.command("post", "1", user="999"), "Only the owner can do that.")
        self.assertIn("You haven't seen draft #1", self.command("post", "1"))
        self.assertIn("Draft #1 (Telegram: Riya), exactly as it will go out:\n\nAaj ka post", self.command("drafts", "1"))
        self.net.on("api.telegram.org", lambda call: __import__("vidur").net.Response(
            200, b'{"ok": true, "result": {"message_id": 5, "id": 1}}'))
        self.assertEqual(self.command("post", "1"), "Posted draft #1. https://t.me/riyacooks/5")
        self.assertIn("No drafts are waiting", self.command("drafts"))
        self.assertIn("Which draft?", self.command("skip"))
        self.assertIn("is not a draft number", self.command("skip", "x"))
        self.assertTrue(self.command("brief", platform="cli", user="").startswith("Vidur · morning update"))
        import enum

        class Platform(enum.Enum):
            TELEGRAM = "telegram"
        self.assertEqual(self.ctx.commands["skip"]("1", source=SimpleNamespace(user_id="999", platform=Platform.TELEGRAM)),
                         "Only the owner can do that.", "Hermes may pass the platform as an enum")
        self.assertIn("Which draft?", self.ctx.commands["post"]("", source=None))
        self.assertIn("Which draft?", self.ctx.commands["post"]("", source=SimpleNamespace(platform="oneshot")))

    def test_every_command_can_sit_in_telegrams_menu_and_alone_only_asks_which(self):
        for name, hint in self.ctx.hints.items():
            self.assertFalse(hint.strip().startswith("<"), f"/{name}: Hermes leaves a '<…>' hint out of the menu")
        self.tool("vidur_draft", text="Aaj ka post")
        self.command("drafts", "1")
        conn = db.connect(self.home / "vidur.db")
        self.addCleanup(conn.close)
        before = conn.execute("SELECT state, posted_at FROM drafts WHERE id = 1").fetchone()
        self.assertIn("Which draft?", self.command("post"))
        self.assertIn("Which draft?", self.command("skip"))
        self.assertIn("Which idea?", self.command("pack"))
        self.assertIn("Which idea?", self.command("idea"))
        self.assertIn("Which title?", self.command("titlecheck"))
        self.assertIn("Which draft?", self.command("photo"))
        self.assertIn("Send it like this: /result", self.command("result"))
        self.assertIn("Which video?", self.command("clip"))
        self.assertEqual(conn.execute("SELECT state, posted_at FROM drafts WHERE id = 1").fetchone(), before,
                         "a tap on /post or /skip in the menu changes nothing")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM marks").fetchone()[0], 0)
        self.assertEqual(self.net.calls, [], "nothing was sent anywhere")

    def test_linkedin_drafts_take_a_screenshot_a_time_and_results(self):
        conn = db.connect(self.home / "vidur.db")
        self.addCleanup(conn.close)
        n = drafts.add(conn, "Mera LinkedIn post", made_by="vidur", target="linkedin")
        t = drafts.add(conn, "Telegram post", made_by="vidur")
        self.assertIn("No photo came in the last", self.command("photo", str(n)))
        self.assertIn("is for Telegram", self.command("photo", str(t)))
        photos = self.home.parent / "cache" / "images"
        photos.mkdir(parents=True)
        (photos / "img_old.jpg").write_bytes(b"old")
        os.utime(photos / "img_old.jpg", (time.time() - 7200, time.time() - 7200))
        (photos / "img_new.png").write_bytes(b"new")
        reply = self.command("photo", str(n))
        self.assertTrue(reply.startswith("Picture changed."))
        kept = Path(drafts.get(conn, n)["image"])
        self.assertEqual((kept.parent, kept.read_bytes()), (self.home / "out" / "linkedin", b"new"),
                         "the newest photo, copied where Hermes' clean-up can't reach it")
        self.assertIn(f"\nMEDIA:{self.home.parent / 'cache' / 'documents' / kept.name}", reply)
        reply = self.command("post", f"{n} 5pm")
        self.assertIn(f"Draft #{n} goes out on", reply)
        self.assertEqual(drafts.get(conn, n)["state"], "scheduled")
        self.assertIn("goes out", self.command("drafts"))
        conn.execute("UPDATE drafts SET state = 'posted', posted_at = ? WHERE id = ?", (int(time.time()), n))
        conn.commit()
        self.assertIn("Saved for draft", self.command("result", f"{n} 900 views 12 likes"))
        self.assertEqual(self.net.calls, [], "nothing was sent anywhere")

    def test_a_voice_note_in_urdu_letters_is_heard_again_as_hindi(self):
        note = self.home / "note.ogg"
        note.write_bytes(b"OggS fake audio")
        self.net.on("api.groq.com/openai/v1/audio/transcriptions",
                    lambda call: __import__("vidur").net.Response(200, b'{"text": "\\u0924\\u094b \\u0938\\u0939\\u0940"}'))
        fix = self.ctx.hooks["pre_llm_call"]
        got = fix(user_message=f'"تو صحیح سے کام کر رہے ہیں" [User sent audio: {note}]', platform="telegram")
        self.assertIn("The same note transcribed as Hindi: \"तो सही\"", got["context"])
        self.assertIn("reply in Roman Hinglish", got["context"])
        self.assertIn(b'name="language"\r\n\r\nhi', self.net.calls[0]["body"])
        english = fix(user_message=f'"Hi Vidur, how are the channels doing" [User sent audio: {note}]', platform="telegram")
        self.assertNotIn("transcribed", english["context"])
        self.assertIn("reply only in plain English", english["context"])
        self.assertNotIn("transcribed", fix(user_message="تو صحیح", platform="telegram")["context"],
                         "typed Urdu letters, no audio: not heard again")
        self.assertEqual(len(self.net.calls), 1)
        self.assertTrue(voice.came_out_urdu("تو صحیح سے کام [User sent audio: /x.ogg]"))
        self.assertFalse(voice.came_out_urdu("हाई विदुर [User sent audio: /x.ogg]"))


class PluginIdeas(PluginHome):
    """The idea commands and the pack tool, on a home folder with a small niche and this week's ideas."""

    def setUp(self):
        super().setUp()
        from unittest import mock
        self.enterContext(mock.patch("time.time", return_value=float(NOW)))   # the commands' "this week"
        self.enterContext(mock.patch("time.sleep"))                         # no real waits between news calls
        from vidur import ideas, settings
        from .helpers import W1, W2, W3
        from .test_ideas import topic
        (self.home / "vidur.yaml").write_text(
            "content:\n  channels:\n    - name: Riya Cooks\n      youtube: %s\n      niche: cooking\n"
            "      watch:\n        - {name: Tadka Lab, youtube: %s}\n        - {name: Desi Rasoi, youtube: %s}\n"
            "        - {name: Chef Rohan, youtube: %s}\n" % (OWN, W1, W2, W3))
        conn = db.connect(self.home / "vidur.db")
        topic(conn, "paneer tikka", (3000, 2500, 300), (5, 6, 8))
        s = settings.load(self.home / "vidur.yaml")
        ideas.make(s, conn, None, NOW, use_ai=False, ask_news=False)
        self.idea = conn.execute("SELECT id FROM ideas WHERE kind = 'long'").fetchone()[0]
        conn.close()

    def test_ideas_and_one_idea(self):
        self.assertIn("RIYA COOKS (cooking", self.command("ideas"))
        self.assertIn("Why:", self.command("ideas", "cooking"))
        self.assertIn("I don't know which channel 'cricket' is", self.command("ideas", "cricket"))
        self.assertIn("THE 4 PARTS OF THE RATING", self.command("idea", self.idea))
        self.assertIn("There is no idea called 'Z99'", self.command("idea", "Z99"))
        self.assertIn("Which idea?", self.command("idea"))
        self.assertEqual(self.command("ideas", user="999"), "Only the owner can do that.")
        self.assertIn("THE 4 PARTS OF THE RATING", self.tool("vidur_ideas", idea_id=self.idea)["idea"])

    def test_pack_marks_the_idea_and_says_what_to_tell_claude_code(self):
        from vidur import net
        from .helpers import rss
        self.net.on("news.google.com/rss/search", lambda call: net.Response(200, rss([("Paneer news", "Mint", NOW)])))
        self.assertEqual(self.command("pack", self.idea, user="999"), "Only the owner can do that.")
        self.assertIn("There is no idea called 'Z99'", self.command("pack", "Z99"))
        reply = self.command("pack", self.idea.lower())
        self.assertTrue(reply.startswith(f"Pack {self.idea} ready:"), reply)
        self.assertIn(f"Write the script for Vidur pack {self.idea}", reply)
        self.assertEqual(self.ctx.posted, [f"Making the pack for {self.idea} (about half a minute)..."])
        self.assertTrue((self.home / "out" / "packs").is_dir())
        got = self.tool("vidur_pack", idea_id=self.idea)
        self.assertIn("You accepted this idea before", got["reply"])
        self.assertIn("Do not write the script", got["tell_owner"])
        conn = db.connect(self.home / "vidur.db")
        self.assertEqual([r[0] for r in conn.execute("SELECT via FROM marks ORDER BY id")], ["command", "chat"])
        self.assertEqual(conn.execute("SELECT state FROM ideas WHERE id = ?", (self.idea,)).fetchone()[0], "taken")
        conn.close()
        self.assertFalse(self.tool("vidur_pack", idea_id="Z99")["ok"])

    def test_alerts_on_and_off(self):
        self.assertIn("Alerts: on", self.command("alerts"))
        self.assertIn("Alerts off", self.command("alerts", "off"))
        self.assertIn("Alerts: OFF", self.command("alerts"))
        self.assertIn("Alerts on", self.command("alerts", "ON"))
        self.assertIn("Alerts off", self.command("alerts", "band"), "the Hindi word still works")
        self.assertEqual(self.command("alerts", "off", user="999"), "Only the owner can do that.")

    def test_week_sends_the_plan_as_two_files(self):
        from vidur import ideas, settings
        conn = db.connect(self.home / "vidur.db")
        ideas.make(settings.load(self.home / "vidur.yaml"), conn, None, NOW, use_ai=False, ask_news=False,
                   week="2027-01-11")                                       # the week Sunday's plan covers
        conn.close()
        self.assertEqual(self.command("week", user="999"), "Only the owner can do that.")
        reply = self.command("week")
        self.assertTrue(reply.startswith("Vidur · next week's plan (Mon 11 Jan – Sun 17 Jan) is ready."), reply)
        files = [Path(line[len("MEDIA:"):]) for line in reply.splitlines() if line.startswith("MEDIA:")]
        self.assertEqual([f.suffix for f in files], [".html", ".md"])
        self.assertTrue(all(f.exists() and f.parent == self.home.parent / "cache" / "documents" for f in files),
                        "on the server the files are sent from Hermes' documents folder")
        self.assertTrue(all((self.home / "out" / "week" / f.name).exists() for f in files))
        self.assertEqual(self.ctx.posted, ["Making the week's plan (a minute or two)..."])
        self.assertEqual(self.net.calls, [], "the week's ideas were there: no new list, no outside calls")

    def test_audit_comments_and_hitrate(self):
        self.assertIn("ONE FIX:", self.command("audit"))
        self.assertIn("ONE FIX:", self.command("audit", "cooking"))
        self.assertIn("I don't know which channel 'cricket' is. Write it like this: /audit gaming", self.command("audit", "cricket"))
        self.assertIn("Vidur never replies", self.command("comments"))
        self.assertIn("Write it like this: /comments gaming", self.command("comments", "cricket"))
        self.assertIn("no idea accepted yet", self.command("hitrate"))
        for name in ("audit", "comments", "hitrate", "daily"):
            self.assertEqual(self.command(name, user="999"), "Only the owner can do that.")

    def test_daily_report(self):
        reply = self.command("daily")
        self.assertTrue(reply.startswith("Vidur · daily report · "), reply)
        self.assertIn("One fix: ", reply)
        self.assertEqual(self.net.calls, [], "the command uses no AI: the 9 AM job adds the two lines")

    def test_the_scout_watches(self):
        self.assertIn("clips · Clip Scout · daily at 08:00 · on", self.command("watches"))
        self.assertIn("tell me first", self.command("jobs"))
        self.assertEqual(self.net.calls, [], "jobs without roles looks nowhere")
        self.net.on("hn.algolia.com", body={"hits": [{"objectID": "1", "title": "GTA 6 trailer 3 is out",
                                                      "points": 900, "created_at_i": int(time.time()) - 3600}]})
        self.net.on("news.google.com", body=b"<?xml version='1.0'?><rss><channel></channel></rss>")
        fake_groq(self.net, lambda system, prompt: {"lines": []})
        self.assertIn("GTA 6 trailer 3 is out", self.command("news"))
        got = self.tool("vidur_scout", action="add", about="GTA 6", time="9pm")
        self.assertEqual((got["watch"], got["on"]), ("W1", False), "a watch asked for by message waits for his yes")
        self.assertIn("Vidur · W1 GTA 6", got["sample_list"])
        self.assertIn("every day at 21:00?", got["tell_owner"])
        self.assertIn('two choices, "Yes" and "No"', got["tell_owner"], "the yes is asked with Hermes' Yes / No buttons")
        self.assertIn("W1: on, daily at 21:00", self.tool("vidur_scout", action="on", watch="W1")["result"])
        self.assertIn("can only be switched off", self.tool("vidur_scout", action="drop", watch="news")["result"])
        self.assertEqual(self.command("clips", user="999"), "Only the owner can do that.")

    def test_rules_and_what_was_learned(self):
        got = self.tool("vidur_learn", action="add", rule="never use the word 'journey'", place="linkedin")
        self.assertFalse(got["on"], "a rule saved in the chat waits for his yes")
        self.assertIn('"Save this rule?", with exactly two choices, "Yes" and "No"', got["tell_owner"])
        self.assertIn(f"/rule on {got['rule']}", self.command("rule"))
        self.assertIn("is on", self.tool("vidur_learn", action="confirm", rule=str(got["rule"]))["result"])
        self.assertIn("Rule 2 saved [Clip Scout]", self.command("rule", "clips: no cricket videos"))
        self.assertIn("Rules: 2 on", self.command("learned"))
        self.assertIn("Rules: 2 on", self.tool("vidur_learn", action="learned")["learned"])
        self.assertEqual(self.command("rule", "x", user="999"), "Only the owner can do that.")
        self.assertEqual(self.net.calls, [], "no AI and no internet")


class PluginAutoDM(PluginHome):
    def add_jobs(self):
        with open(self.home / "vidur.yaml", "a") as f:
            f.write("instagram:\n  autodm:\n"
                    "    oracle: {account: cooking, post: \"https://www.instagram.com/reel/ORACLE1/\", "
                    "message: \"Here is the guide: https://example.com/g\"}\n"
                    "    linux: {account: cooking, post: \"https://www.instagram.com/reel/LINUX22/\"}\n")

    def test_autodm_is_his_switch_by_name(self):
        self.assertEqual(self.command("autodm", "oracle on", user="999"), "Only the owner can do that.")
        self.assertIn("none set up yet", self.command("autodm"))
        self.assertIn("No auto-DM called 'oracle'", self.command("autodm", "oracle on"))
        self.add_jobs()
        self.assertIn("Vidur · Instagram auto-DM 'linux' · OFF", self.command("autodm"))
        self.assertIn("can't start yet", self.command("autodm", "linux on"))
        self.assertIn("instagram.autodm.linux.message", self.command("autodm", "linux on"))
        got = self.command("autodm", "Oracle on")
        self.assertIn("Switched on 'oracle'", got)
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", got)
        self.assertIn('The DM: "Here is the guide: https://example.com/g"', got)
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", self.command("autodm", "oracle"))
        ask = self.command("autodm", "off")
        self.assertTrue(ask.startswith("Which one? /autodm oracle off · /autodm linux off"), ask)
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", self.command("autodm", "oracle"), "never guesses")
        self.assertTrue(self.command("autodm", "on").startswith("Which one? /autodm oracle on"))
        self.assertIn("Switched off 'oracle'", self.command("autodm", "off oracle"))
        self.assertIn("No auto-DM called 'netflix'", self.command("autodm", "netflix off"))
        self.assertIn("/autodm oracle on or /autodm oracle off", self.command("autodm", "oracle maybe now"))
        self.assertEqual(self.net.calls, [], "the switch itself sends nothing")

    def test_the_ai_can_only_stop_an_auto_dm(self):
        self.add_jobs()
        self.command("autodm", "oracle on")
        props = self.ctx.tools["vidur_autodm_stop"][2]["parameters"]["properties"]
        self.assertEqual(list(props), ["name"], "a name only: no on, no text, no post")
        stop = self.ctx.tools["vidur_autodm_stop"][1]
        got = json.loads(stop({"name": "Oracle auto DM off"}))
        self.assertIn("Switched off 'oracle'", got["reply"])
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · OFF", self.command("autodm", "oracle"))
        self.assertTrue(json.loads(stop({"name": ""}))["reply"].startswith("Which one?"))
        self.assertTrue(json.loads(stop({}))["reply"].startswith("Which one?"))
        self.command("autodm", "oracle on")
        self.assertEqual(json.loads(stop({"name": "all"}))["reply"], "Switched off: 'oracle'. No more DMs go out.")
        self.assertEqual(self.net.calls, [])

    def test_the_ai_can_see_how_an_auto_dm_is_going_and_change_nothing(self):
        self.add_jobs()
        look = self.ctx.tools["vidur_autodm_status"][1]
        self.assertEqual(list(self.ctx.tools["vidur_autodm_status"][2]["parameters"]["properties"]), ["name"])
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · OFF", json.loads(look({"name": "oracle"}))["reply"])
        self.command("autodm", "oracle on")
        got = json.loads(look({"name": "Oracle auto DM"}))["reply"]
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", got)
        self.assertIn("Sent: 0 · failed: 0", got)
        self.assertIn("Writes in the last hour (DMs, public replies and hides, all auto-DMs): 0 of 20 allowed.", got)
        both = json.loads(look({}))["reply"]
        self.assertIn("'oracle'", both)
        self.assertIn("'linux'", both)
        self.assertIn("No auto-DM called 'netflix'", json.loads(look({"name": "netflix"}))["reply"])
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", self.command("autodm", "oracle"), "still on")
        self.assertEqual(self.net.calls, [])


class PluginAutoDMStart(PluginHome):
    """Starting an auto-DM from a reel's link in the chat, and his own texts: only what is in his own message."""

    NEW = "https://www.instagram.com/reel/NEWREEL7/"

    def setUp(self):
        super().setUp()
        conn = db.connect(self.home / "vidur.db")
        db.set_meta(conn, "instagram_accounts", {"riyacooks": {"user_id": "77", "username": "riya.cooks"}})
        conn.commit()
        conn.close()
        self.passes.data["instagram:riyacooks"] = "SUAT-tok"
        self.caption = 'Free Oracle VPS 🔥 Comment "Oracle"'
        self.net.on("graph.facebook.com/v25.0/77/media", lambda call: net.Response(200, json.dumps({"data": [
            {"id": "M9", "permalink": self.NEW, "caption": self.caption}]}).encode()))
        self.suggestion = {"name": "oracle", "message": "Here is the guide: [your link]", "public_reply": "Sent 📩"}
        self.asked = fake_groq(self.net, lambda system, prompt: self.suggestion)
        self.sent = []

    def hear(self, text, platform="telegram"):
        self.ctx.hooks["pre_llm_call"](user_message=text, platform=platform)

    def telegram(self, call):
        self.sent.append(json.loads(call["body"]))
        return net.Response(200, b'{"ok": true, "result": {"message_id": 7}}')

    def graph_writes(self):
        return [c for c in self.net.calls if "graph.facebook.com" in c["url"] and c["method"] == "POST"]

    def texts(self, **params):
        return json.loads(self.ctx.tools["vidur_autodm_text"][1](params))["reply"]

    def test_the_start_tool_works_only_with_the_link_in_his_own_message(self):
        props = self.ctx.tools["vidur_autodm_start"][2]["parameters"]
        self.assertEqual((list(props["properties"]), props["required"]), (["link", "name"], ["link"]))
        refused = "Send me the reel's link in your message and I'll start it."
        self.hear("auto DM my latest reel please")
        self.assertEqual(self.tool("vidur_autodm_start", link=self.NEW)["reply"], refused, "the link isn't in it")
        self.hear(f"[IMPORTANT: You are running as a scheduled cron job] {self.NEW}", platform="cron")
        self.assertEqual(self.tool("vidur_autodm_start", link=self.NEW)["reply"], refused, "a timed job isn't him")
        self.hear(f"https://www.instagram.com/reel/OTHER11/ auto DM karo")
        self.assertEqual(self.tool("vidur_autodm_start", link=self.NEW)["reply"], refused, "another reel's link")
        self.assertEqual(self.net.calls, [], "a refusal reads nothing")
        with open(self.home / "keys.env", "a") as f:
            f.write("TELEGRAM_HOME_CHANNEL=111\n")
        self.net.on("api.telegram.org", self.telegram)
        self.hear(f"auto DM this reel {self.NEW}?igsh=abc")
        got = self.tool("vidur_autodm_start", link=self.NEW + "?igsh=abc")
        self.assertEqual(got["reply"], "Started 'oracle', waiting for your texts. The card with its buttons is in your "
                                       "chat.")
        self.assertIn("Don't repeat the card", got["tell_owner"])
        card = self.sent[0]
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON, waiting for your texts", card["text"])
        self.assertEqual([b["callback_data"] for row in card["reply_markup"]["inline_keyboard"] for b in row],
                         ["vd:as:oracle", "vd:ad:oracle", "vd:ao:oracle"])
        self.assertEqual(self.graph_writes(), [], "nothing is sent to Instagram on start")
        self.assertEqual(self.tool("vidur_autodm_start", link=self.NEW + "?igsh=abc")["reply"],
                         "'oracle' is already on for this reel. The card with its buttons is in your chat.")

    def test_the_text_tool_takes_only_his_own_words_and_his_link(self):
        got = self.command("autodm", self.NEW)
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON, waiting for your texts", got)
        self.assertIn("The caption has no link, so the suggested DM has [your link]", got)
        props = self.ctx.tools["vidur_autodm_text"][2]["parameters"]
        self.assertEqual((list(props["properties"]), props["required"]), (["name", "dm", "reply", "link"], ["name"]))
        refused = self.plugin.TEXT_REFUSED
        self.hear("use the suggested one")
        self.assertEqual(self.texts(name="oracle", link="https://example.com/vps"),
                         refused, "a link he didn't send")
        self.hear("use the suggested one, link is https://example.com/vps")
        got = self.texts(name="oracle", link="https://example.com/vps")
        self.assertEqual(got, "'oracle' now uses these texts:\nDM: \"Here is the guide: https://example.com/vps\"\n"
                              "Public reply: \"Sent 📩\"")
        self.hear("DM:   Guide yahan hai https://example.com/g\nReply: DM check karo!")
        self.assertEqual(self.texts(name="oracle", dm="Guide here https://example.com/g"),
                         refused, "changed words are not his words")
        got = self.texts(name="Oracle auto DM", dm="Guide yahan hai https://example.com/g",
                        reply="DM check karo!")
        self.assertIn('DM: "Guide yahan hai https://example.com/g"', got)
        self.assertIn('Public reply: "DM check karo!"', got)
        self.assertIn("No auto-DM called 'netflix'",
                      self.texts(name="netflix", reply="DM check karo!"))
        self.assertEqual(self.graph_writes(), [])

    def test_autodm_with_a_link_starts_and_off_with_a_link_stops(self):
        self.assertEqual(self.command("autodm", self.NEW, user="999"), "Only the owner can do that.")
        self.assertIn("waiting for your texts", self.command("autodm", self.NEW))
        self.assertIn("'oracle' is already on for this reel.", self.command("autodm", self.NEW))
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", self.command("autodm"))
        self.assertIn("Switched off 'oracle'", self.command("autodm", f"off {self.NEW}"))
        self.assertIn("Started 'oracle' again for this reel", self.command("autodm", self.NEW))
        self.assertIn("Switched off 'oracle'", json.loads(self.ctx.tools["vidur_autodm_stop"][1](
            {"name": self.NEW}))["reply"], "the AI may stop one by its link too")
        self.assertEqual(self.graph_writes(), [])


class PluginButtons(PluginIdeas):
    """Cards with buttons in his Telegram chat, and a tap reaching Vidur through Hermes' Telegram app."""

    def telegram(self, call):
        method = call["url"].rsplit("/", 1)[-1]
        self.sent.append((method, json.loads(call["body"]) if call["body"] else {}))
        return __import__("vidur").net.Response(200, b'{"ok": true, "result": {"message_id": 50}}')

    def setUp(self):
        super().setUp()
        self.sent = []
        self.net.on("api.telegram.org", self.telegram)

    def test_in_his_chat_vidur_sends_the_card_himself_with_its_buttons(self):
        self.assertIsNone(self.command("idea", self.idea, chat="111"), "Hermes sends nothing more")
        method, body = self.sent[0]
        self.assertEqual((method, body["chat_id"], body["parse_mode"]), ("sendMessage", "111", "HTML"))
        self.assertIn("THE 4 PARTS OF THE RATING", body["text"])
        self.assertEqual([b["text"] for b in body["reply_markup"]["inline_keyboard"][0]], ["✅ Accept", "✖ Reject"])
        self.assertIsNone(self.command("ideas", chat="111"))
        self.assertEqual(self.sent[1][1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], f"vd:io:{self.idea}")
        self.tool("vidur_draft", text="Aaj ka post")
        self.assertIsNone(self.command("drafts", "1", chat="111"))
        self.assertEqual(self.sent[2][1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], "vd:dp:1")
        self.assertIsNone(self.command("drafts", chat="111"))
        self.assertIsNone(self.command("brief", chat="111"))
        self.assertTrue(self.sent[-1][1]["text"].startswith("Vidur · morning update"))
        self.assertIn(f"vd:io:{self.idea}", json.dumps(self.sent[-1][1]["reply_markup"]), "the top ideas open")
        self.assertEqual(self.command("post", "9", chat="111"), "There is no draft #9. See /drafts.",
                         "commands without buttons answer the old way")

    def test_elsewhere_or_when_telegram_fails_the_same_text_goes_the_old_way(self):
        self.assertIn("THE 4 PARTS OF THE RATING", self.command("idea", self.idea), "no chat known: plain text")
        self.assertIn("THE 4 PARTS OF THE RATING", self.command("idea", self.idea, platform="cli", chat="1"))
        self.assertEqual(self.sent, [])
        self.net.on("api.telegram.org", lambda call: __import__("vidur").net.Response(502, b"{}"))
        reply = self.command("idea", self.idea, chat="111")
        self.assertIn("THE 4 PARTS OF THE RATING", reply)
        self.assertIn(f"To accept it: /pack {self.idea}", reply, "the text still says the command")

    def test_a_tap_reaches_vidur_only_through_his_own_button_prefix(self):
        import asyncio
        import types
        added = []

        class Handler:
            def __init__(self, callback, pattern=None):
                self.callback, self.pattern = callback, pattern
        ext = types.ModuleType("telegram.ext")
        ext.CallbackQueryHandler = Handler
        tg = types.ModuleType("telegram")
        tg.ext = ext
        old = {k: sys.modules.get(k) for k in ("telegram", "telegram.ext")}
        sys.modules.update({"telegram": tg, "telegram.ext": ext})
        self.addCleanup(lambda: [sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v)
                                 for k, v in old.items()])
        self.ctx.telegram(SimpleNamespace(add_handler=added.append), object())
        self.assertEqual(added[0].pattern, r"^vd:", "Hermes' own buttons are left alone")
        button = SimpleNamespace(text="✖ Reject", callback_data=f"vd:is:{self.idea}")
        message = SimpleNamespace(chat_id=111, message_id=9,
                                  reply_markup=SimpleNamespace(inline_keyboard=[[button]]))

        def tap(user):
            q = SimpleNamespace(id="q9", data=f"vd:is:{self.idea}", from_user=SimpleNamespace(id=user), message=message)

            async def run():
                await added[0].callback(SimpleNamespace(callback_query=q), None)
                await asyncio.gather(*list(self.plugin._TASKS))
            asyncio.run(run())
        tap(999)
        self.assertEqual(self.sent[0][1]["text"], "This button is only for the owner.")
        conn = db.connect(self.home / "vidur.db")
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("SELECT state FROM ideas WHERE id = ?", (self.idea,)).fetchone()[0], "new")
        tap(111)
        self.assertEqual([m for m, _ in self.sent[1:]], ["answerCallbackQuery", "editMessageReplyMarkup"])
        self.assertEqual(conn.execute("SELECT state FROM ideas WHERE id = ?", (self.idea,)).fetchone()[0], "skipped")


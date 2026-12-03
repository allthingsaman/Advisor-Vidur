"""The plugin as Hermes loads it: its tools, its commands (owner only), its guard, and the voice-note fix."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from vidur import db, voice
from vidur.publish import drafts

from .helpers import NOW, OWN, Base, fake_groq, seed_niche

ROOT = Path(__file__).resolve().parent.parent


def load_plugin():
    spec = importlib.util.spec_from_file_location("hermes_plugins.vidur_test", ROOT / "plugin" / "__init__.py",
                                                  submodule_search_locations=[str(ROOT / "plugin")])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Ctx:
    def __init__(self):
        self.tools, self.commands, self.hooks = {}, {}, {}

    def register_tool(self, name, toolset, handler, schema):
        self.tools[name] = (toolset, handler, schema)

    def register_command(self, name, handler, description="", args_hint=""):
        self.commands[name] = handler

    def register_hook(self, name, callback):
        self.hooks[name] = callback


class Plugin(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.home))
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

    def command(self, name, arg="", user="111", platform="telegram"):
        return self.ctx.commands[name](arg, source=SimpleNamespace(user_id=user, platform=platform))

    def test_what_hermes_gets(self):
        self.assertEqual(sorted(self.ctx.tools), ["vidur_draft", "vidur_ideas", "vidur_numbers", "vidur_today"])
        self.assertEqual({t[0] for t in self.ctx.tools.values()}, {"vidur"})
        self.assertEqual(sorted(self.ctx.commands), ["brief", "drafts", "post", "skip"])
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
        self.assertTrue(self.tool("vidur_today")["brief"].startswith("Vidur · subah ka update"))
        self.assertIn("Ratings: UNTESTED", self.tool("vidur_ideas")["ideas"])
        self.assertIn("Not connected", self.tool("vidur_numbers")["numbers"])
        got = self.tool("vidur_draft", text="Aaj ka post")
        self.assertEqual((got["draft"], got["posted"]), (1, False))
        self.assertIn("You cannot post it", got["tell_aman"])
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
        self.assertTrue(self.command("brief", platform="cli", user="").startswith("Vidur · subah ka update"))
        import enum

        class Platform(enum.Enum):
            TELEGRAM = "telegram"
        self.assertEqual(self.ctx.commands["skip"]("1", source=SimpleNamespace(user_id="999", platform=Platform.TELEGRAM)),
                         "Only the owner can do that.", "Hermes may pass the platform as an enum")
        self.assertIn("Which draft?", self.ctx.commands["post"]("", source=None))
        self.assertIn("Which draft?", self.ctx.commands["post"]("", source=SimpleNamespace(platform="oneshot")))

    def test_a_voice_note_in_urdu_letters_is_heard_again_as_hindi(self):
        note = self.home / "note.ogg"
        note.write_bytes(b"OggS fake audio")
        self.net.on("api.groq.com/openai/v1/audio/transcriptions",
                    lambda call: __import__("vidur").net.Response(200, b'{"text": "\\u0924\\u094b \\u0938\\u0939\\u0940"}'))
        fix = self.ctx.hooks["pre_llm_call"]
        got = fix(user_message=f'"تو صحیح سے کام کر رہے ہیں" [User sent audio: {note}]', platform="telegram")
        self.assertIn("The same note transcribed as Hindi: \"तो सही\"", got["context"])
        self.assertIn(b'name="language"\r\n\r\nhi', self.net.calls[0]["body"])
        self.assertIsNone(fix(user_message=f'"Hi Vidur" [User sent audio: {note}]', platform="telegram"))
        self.assertIsNone(fix(user_message="تو صحیح", platform="telegram"), "typed Urdu letters, no audio: left alone")
        self.assertTrue(voice.came_out_urdu("تو صحیح سے کام [User sent audio: /x.ogg]"))
        self.assertFalse(voice.came_out_urdu("हाई विदुर [User sent audio: /x.ogg]"))

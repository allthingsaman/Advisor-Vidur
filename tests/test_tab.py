"""Step 1b, the Vidur tab: what each part shows, the checks before a save, the backups, and that no key or pass
ever reaches the page. Also the tab's web API, loaded with a stand-in for the web library."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

from vidur import db, tab
from vidur.publish import drafts, linkedin

from .helpers import ALL_SECRETS, DAY, GROQ_SECRETS, NOW, Base, fake_groq

SETTINGS = """# my settings
owner: {call_me: Riya}
content:
  channels:
    - name: Riya Cooks
      youtube: UCaaaaaaaaaaaaaaaaaaaaaa
      niche: cooking
      watch:
        - {name: Tadka Lab, youtube: "@tadkalab"}
ai:
  checker: {service: groq, model: test-model}
"""
BOT = "123456:FAKEbotTOKENfake"
APP = {"LINKEDIN_CLIENT_ID": "cid-123", "LINKEDIN_CLIENT_SECRET": "li-secret-xyz"}
ENV = {"TELEGRAM_BOT_TOKEN": BOT, "TELEGRAM_ALLOWED_USERS": "111", "GROQ_API_KEY": GROQ_SECRETS[0], **APP}
JOBS = {"jobs": [
    {"name": "vidur-collect", "schedule": {"kind": "cron", "expr": "40 6-21 * * *"}, "schedule_display": "40 6-21 * * *",
     "enabled": True, "last_status": "ok", "last_run_at": "2027-01-10T06:40:00+05:30",
     "next_run_at": "2027-01-10T07:40:00+05:30"},
    {"name": "vidur-brief", "schedule": {"kind": "cron", "expr": "0 7 * * *"}, "enabled": True,
     "last_status": "error", "last_error": f"boom {GROQ_SECRETS[0]}"},
    {"name": "reminder-2pm", "schedule": {"kind": "once"}, "enabled": True}]}


class TabBase(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.hh = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: (shutil.rmtree(self.home), shutil.rmtree(self.hh)))
        (self.home / "vidur.yaml").write_text(SETTINGS)
        os.chmod(self.home / "vidur.yaml", 0o600)
        (self.hh / "SOUL.md").write_text("You are Vidur.\n")
        (self.hh / "cron").mkdir()
        (self.hh / "cron" / "jobs.json").write_text(json.dumps(JOBS))

    def assertClean(self, got):
        text = json.dumps(got)
        for s in ALL_SECRETS + [BOT, BOT.split(":")[1], "li-secret-xyz", "LI-tok"]:
            self.assertNotIn(s, text, "a key or pass reached the page")


class Setup(TabBase):
    def test_the_checklist_says_what_is_set_up_and_what_is_missing(self):
        got = tab.setup(self.home, self.hh, environ={}, now=NOW)
        state = {r["id"]: r["state"] for r in got["checks"]}
        self.assertEqual(state["settings"], "ok")
        self.assertEqual(state["persona"], "ok")
        for missing in ("telegram", "ai", "youtube_key", "youtube", "linkedin", "collect"):
            self.assertEqual(state[missing], "todo", missing)
        self.assertEqual(state["jobs"], "problem", "vidur-brief went wrong last time")
        self.assertEqual([j["name"] for j in got["jobs"]], ["vidur-brief", "vidur-collect"], "his reminders left out")
        self.assertEqual(got["jobs"][1]["last_at"], "10 Jan, 06:40")
        self.assertEqual(got["done"], 2)
        how = {r["id"]: r["how"] for r in got["checks"]}
        self.assertIn("Channels page", how["telegram"])

        got = tab.setup(self.home, self.hh, environ=ENV, now=NOW)
        state = {r["id"]: r["state"] for r in got["checks"]}
        self.assertEqual((state["telegram"], state["ai"]), ("ok", "ok"))
        self.assertClean(got)

    def test_broken_settings_are_shown_and_the_rest_still_works(self):
        (self.home / "vidur.yaml").write_text("owner: [oops\n")
        got = tab.setup(self.home, self.hh, environ=ENV, now=NOW)
        first = got["checks"][0]
        self.assertEqual((first["id"], first["state"]), ("settings", "problem"))
        self.assertIn("can't be read as YAML", first["note"])
        self.assertEqual(len(got["checks"]), 9 - 1, "every row but the channel connections")

    def test_the_live_tests_make_one_small_call_each_and_show_no_key(self):
        self.net.on("api.telegram.org", body={"ok": True, "result": {"id": 1, "username": "riya_vidur_bot"}})
        fake_groq(self.net, lambda system, prompt: "ok")
        self.net.on("youtube/v3/channels", status=403, body={"error": {"message": f"bad key {GROQ_SECRETS[0]}"}})
        got = {r["id"]: r for r in tab.tests(self.home, self.hh, environ=ENV, now=NOW)}
        self.assertEqual(got["telegram"]["state"], "ok")
        self.assertIn("@riya_vidur_bot", got["telegram"]["note"])
        self.assertEqual(got["ai"]["state"], "ok")
        self.assertIn("groq test-model", got["ai"]["note"])
        self.assertEqual(got["youtube_key"]["state"], "problem", "no YouTube key in this test")
        self.assertNotIn("linkedin", got, "tested only once he has signed in")
        self.assertClean(got)
        self.assertFalse(any("sendMessage" in u for u in self.net.urls()), "nothing is sent")


class Connections(TabBase):
    def test_linkedin_sign_in_in_two_steps_on_the_page(self):
        got = tab.connections_view(self.home, environ=APP, now=NOW)
        self.assertEqual((got["linkedin"]["app"], got["linkedin"]["connected"]), (True, False))
        self.assertEqual([c["connected"] for c in got["youtube"]], [False])
        self.assertFalse(tab.linkedin_start(self.home, environ={}, now=NOW)["ok"], "no app keys yet")
        started = tab.linkedin_start(self.home, environ=APP, now=NOW)
        self.assertIn("linkedin.com/oauth/v2/authorization", started["url"])
        state = dict(p.split("=", 1) for p in started["url"].split("?", 1)[1].split("&"))["state"]
        wrong = tab.linkedin_finish(self.home, "https://localhost/vidur/?code=C&state=nope", environ=APP, now=NOW)
        self.assertIn("isn't from this sign-in", wrong["error"])
        late = tab.linkedin_finish(self.home, f"https://localhost/vidur/?code=C&state={state}", environ=APP,
                                   now=NOW + 16 * 60)
        self.assertIn("Start the sign-in again", late["error"])
        self.net.on("linkedin.com/oauth/v2/accessToken", body={"access_token": "LI-tok", "expires_in": 60 * DAY})
        self.net.on("api.linkedin.com/v2/userinfo", body={"sub": "abc123", "name": "Riya Sharma"})
        done = tab.linkedin_finish(self.home, f"https://localhost/vidur/?code=C9&state={state}", environ=APP, now=NOW + 60)
        self.assertEqual((done["ok"], done["name"], done["days"]), (True, "Riya Sharma", 60))
        self.assertEqual(self.passes.data, {"linkedin": "LI-tok"}, "the pass is kept in the store, not the page")
        again = tab.linkedin_finish(self.home, f"https://localhost/vidur/?code=C9&state={state}", environ=APP, now=NOW + 90)
        self.assertFalse(again["ok"], "one address signs in once")
        got = tab.connections_view(self.home, environ=APP, now=NOW + DAY)
        self.assertEqual((got["linkedin"]["connected"], got["linkedin"]["days_left"]), (True, 59))
        self.assertClean(got)
        checks = {r["id"]: r["state"] for r in tab.setup(self.home, self.hh, environ={}, now=NOW + DAY)["checks"]}
        self.assertEqual(checks["linkedin"], "ok")
        self.assertEqual(tab.linkedin_remove(self.home), {"ok": True})
        self.assertEqual(self.passes.data, {})


class You(TabBase):
    def test_what_vidur_knows_about_him(self):
        got = tab.you(self.home)
        self.assertEqual(got["call_me"], "Riya")
        self.assertEqual(got["channels"][0]["name"], "Riya Cooks")
        self.assertEqual(got["channels"][0]["watching"], 1)
        self.assertEqual([w["name"] for w in got["watches"]][:1], ["Clip Scout"])
        self.assertTrue(got["week_goals"] and got["week_goals"][0]["default"])
        self.assertEqual(tab.settings_file(self.home)["text"], SETTINGS)

    def test_the_settings_file_is_checked_before_it_is_saved_and_the_old_one_is_kept(self):
        bad = tab.save_settings(self.home, "owner: [oops", save=True, now=NOW)
        self.assertFalse(bad["ok"])
        self.assertTrue(any("vidur.yaml" in p for p in bad["problems"]))
        self.assertFalse(any(".checking" in p for p in bad["problems"]), "his file's name, not the trial copy's")
        wrong = tab.save_settings(self.home, SETTINGS.replace("youtube: UCaaaaaaaaaaaaaaaaaaaaaa", "youtube: 12"),
                                  save=True, now=NOW)
        self.assertFalse(wrong["ok"], "a check of the settings themselves, not only the YAML")
        self.assertEqual((self.home / "vidur.yaml").read_text(), SETTINGS, "nothing saved after a failed check")
        changed = SETTINGS.replace("Riya}", "Riya R}")
        looked = tab.save_settings(self.home, changed, save=False, now=NOW)
        self.assertEqual((looked["ok"], looked["saved"]), (True, False))
        self.assertEqual((self.home / "vidur.yaml").read_text(), SETTINGS, "a check alone saves nothing")
        saved = tab.save_settings(self.home, changed, save=True, now=NOW)
        self.assertTrue(saved["saved"])
        self.assertEqual((self.home / "vidur.yaml").read_text(), changed)
        self.assertEqual((self.home / saved["backup"]).read_text(), SETTINGS)
        self.assertTrue(saved["backup"].startswith("vidur.yaml.before-tab-"))
        self.assertEqual(os.stat(self.home / "vidur.yaml").st_mode & 0o777, 0o600, "still locked")
        self.assertIn("Nothing changed", tab.save_settings(self.home, changed, save=True, now=NOW)["summary"])
        second = tab.save_settings(self.home, SETTINGS, save=True, now=NOW)
        self.assertNotEqual(second["backup"], saved["backup"], "a second save in the same minute keeps both")
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name.startswith(".")), [], "no trial copy left")
        self.assertEqual(tab.you(self.home)["call_me"], "Riya")


class Posts(TabBase):
    def test_the_queue_is_shown_by_state_and_nothing_here_publishes(self):
        conn = db.connect(self.home / "vidur.db")
        a = drafts.add(conn, "Waiting post\nline two", made_by="vidur", target="linkedin", now=NOW, source="Work log: x")
        b = drafts.add(conn, "Timed post", made_by="vidur", target="linkedin", now=NOW)
        c = drafts.add(conn, "Posted one", made_by="chat", now=NOW)
        d = drafts.add(conn, "Dropped one", made_by="chat", now=NOW)
        conn.execute("UPDATE drafts SET state = 'scheduled', scheduled_at = ? WHERE id = ?", (NOW + 3600, b))
        conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, results = ? WHERE id = ?",
                     (NOW, json.dumps({"views": 900}), c))
        drafts.skip(conn, d)
        conn.commit()
        conn.close()
        got = tab.posts(self.home)
        self.assertEqual([p["id"] for p in got["waiting"]], [a])
        self.assertEqual(got["waiting"][0]["place"], "LinkedIn")
        self.assertEqual(got["waiting"][0]["source"], "Work log: x")
        self.assertEqual([p["id"] for p in got["timed"]], [b])
        self.assertEqual(got["timed"][0]["goes_out"], "10 Jan 2027, 07:30")
        self.assertEqual(got["posted"][0]["results"], {"views": 900})
        self.assertEqual([p["id"] for p in got["skipped"]], [d])
        code = Path(tab.__file__).read_text()
        for call in ("drafts.post(", "publish_due(", "linkedin.post(", "telegram.send(", "sendMessage"):
            self.assertNotIn(call, code, "the tab has no way to post")


class Persona(TabBase):
    def test_the_persona_is_saved_with_a_backup_and_running_chats_are_told(self):
        self.assertEqual(tab.persona(self.home, self.hh)["text"], "You are Vidur.\n")
        self.assertFalse(tab.save_persona(self.home, "  \n", self.hh, refresh=None)["ok"])
        told = []
        got = tab.save_persona(self.home, "You are Vidur, blunt.", self.hh, refresh=lambda: told.append(1) or "3 chats",
                               now=NOW)
        self.assertEqual((got["saved"], got["note"]), (True, "3 chats"))
        self.assertEqual((self.hh / "SOUL.md").read_text(), "You are Vidur, blunt.\n")
        self.assertEqual((self.hh / got["backup"]).read_text(), "You are Vidur.\n")
        self.assertTrue((self.home / tab.PERSONA_MARK).exists(), "deploy.sh then keeps this persona")
        self.assertTrue(tab.persona(self.home, self.hh)["from_tab"])
        self.assertFalse(tab.save_persona(self.home, "You are Vidur, blunt.\n", self.hh, refresh=None)["saved"])
        self.assertEqual(told, [1])


class WebApi(TabBase):
    """plugin/dashboard/plugin_api.py with a stand-in for FastAPI (not on the laptop): every route calls the tab."""

    def setUp(self):
        super().setUp()
        routes = {}

        class Router:
            def _add(self, method, path):
                def deco(fn):
                    routes[(method, path)] = fn
                    return fn
                return deco

            def get(self, path, **kw):
                return self._add("GET", path)

            def post(self, path, **kw):
                return self._add("POST", path)

        fake = types.ModuleType("fastapi")
        fake.APIRouter = Router
        self._old = sys.modules.get("fastapi")
        sys.modules["fastapi"] = fake
        self.addCleanup(self._restore)
        os.environ["VIDUR_HOME"] = str(self.home)
        spec = importlib.util.spec_from_file_location(
            "vidur_tab_api_test", Path(__file__).resolve().parent.parent / "plugin" / "dashboard" / "plugin_api.py")
        self.api = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.api)
        self.routes = routes

    def _restore(self):
        os.environ.pop("VIDUR_HOME", None)
        if self._old is None:
            sys.modules.pop("fastapi", None)
        else:
            sys.modules["fastapi"] = self._old

    def test_every_route_calls_the_tab_and_a_failure_is_one_plain_line(self):
        self.assertEqual(sorted(self.routes), sorted([
            ("GET", "/setup"), ("POST", "/setup/test"), ("GET", "/connections"), ("POST", "/linkedin/start"),
            ("POST", "/linkedin/finish"), ("POST", "/linkedin/remove"), ("GET", "/you"), ("GET", "/settings-file"),
            ("POST", "/settings-file"), ("GET", "/posts"), ("GET", "/persona"), ("POST", "/persona")]))
        self.assertEqual(self.routes[("GET", "/you")]()["call_me"], "Riya")
        self.assertFalse(self.routes[("POST", "/settings-file")]({"text": "owner: [", "save": True})["ok"])
        self.assertEqual((self.home / "vidur.yaml").read_text(), SETTINGS)
        self.assertEqual(self.routes[("GET", "/posts")]()["waiting"], [])
        broken = self.routes[("POST", "/linkedin/finish")]("not a dict")
        self.assertFalse(broken["ok"])
        self.assertIn("error", broken)

    def test_the_manifest_names_the_tab_and_its_files(self):
        folder = Path(__file__).resolve().parent.parent / "plugin" / "dashboard"
        m = json.loads((folder / "manifest.json").read_text())
        self.assertEqual((m["name"], m["label"], m["tab"]["path"]), ("vidur", "Vidur", "/vidur"))
        for f in (m["entry"], m["css"], m["api"]):
            self.assertTrue((folder / f).exists(), f)
        js = (folder / m["entry"]).read_text()
        self.assertIn('register("vidur"', js)
        import re
        used = set(re.findall(r'(?:call|useData)\("(/[^"]+)"', js))
        api = (folder / m["api"]).read_text()
        offered = set(re.findall(r'@router\.(?:get|post)\("(/[^"]+)"', api))
        self.assertEqual(used, offered, "the page calls exactly the routes the API has")
        self.assertFalse({p for p in offered if "post" in p and p != "/posts"}, "no route that posts")


if __name__ == "__main__":
    unittest.main()

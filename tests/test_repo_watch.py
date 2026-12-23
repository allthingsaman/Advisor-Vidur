"""The repo watch at work (VD-002, phase 2): collecting, the night, one message per need, the Sunday list, his answers, the
log days. The judge itself is tested in test_repos.py; here it is a stand-in. All repos and pages are made up."""
import json
import tempfile
from pathlib import Path
from unittest import mock

from vidur import ai, buttons, db, health, instagram, net
from vidur.scout import repo_watch as rw
from vidur.scout import repos, watches

from .helpers import DAY, NOW, Base, pool, settings

SUNDAY = NOW + 4 * 3600                          # NOW is Sunday 06:30 in India; the watch goes at 09:30, so 10:30 here
MONDAY = SUNDAY + DAY
NIGHT = NOW - 3 * 3600                           # 03:30


def conf(**over):
    return settings(scout={"repos": {"on": True, "time": "09:30", "pages": ["repo.page"], "trending": True,
                                     "log_only": False, "reader": "/no/python", **over}})


def gh(name, stars=50, **over):
    return {"full_name": name, "name": name.split("/")[1], "stargazers_count": stars, "license": {"spdx_id": "MIT"},
            "language": "Python", "created_at": "2026-10-01T00:00:00Z", **over}


def said(size=8, project="vidur", need="A tool that attacks the chat on purpose.", step="sent", **over):
    """What the judge answers for a find."""
    return {"send": size >= 7, "step": step, "why": "Finds holes.", "near": size == 6, "on_hold": False,
            "look": {"verdict": "LOOK", "project": project, "touches": need, "does": "Attacks a chat bot",
                     "today": "nothing yet", "better": "x"},
            "code": {"verdict": "REAL"}, "doubt": {"size": size, "gain": "Finds holes before a stranger does.",
                                                   "catch": "Only English.", "first_step": "Run it once."}, **over}


class Watch(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        folder = self.home / "cards" / "projects"
        folder.mkdir(parents=True)
        (folder / "vidur.md").write_text("# Vidur\nState: growing. Card written for version 1.0.0\n")
        (folder / "clipkaro.md").write_text("# ClipKaro\nState: complete. Card written for version 3.4.1, today\n")
        self.settings, self.pool = conf(), pool(self.conn)
        self.exists = {"ann/brushy", "bob/mixer", "eve/spray"}

        def search(call):
            q = call["query"]["q"]
            if "in:name" in q:
                name = q.split()[0]
                return net.Response(200, json.dumps({"items": [gh(f"big/{name}", 9000), gh(f"small/{name}", 20)]}).encode())
            asked = [w[5:] for w in q.split() if w.startswith("repo:")]
            return net.Response(200, json.dumps({"items": [gh(x) for x in sorted(self.exists) if x in asked]}).encode())
        self.net.on("api.github.com/search", search)
        self.net.on("api.github.com/repos/", status=404)
        self.net.on("raw.githubusercontent.com", body="# readme")
        self.net.on("github.com/trending", body=self.trend("ann/brushy", "bob/mixer"))
        self.net.on("cdn.example", body=b"picture")

    def trend(self, *names):
        return "".join(f'<article class="Box-row"><h2 class="h3"><a href="/{n}">x</a></h2></article>' for n in names)

    def row(self, repo="ann/brushy", got=None, at=NOW, **change):
        """A judged find in the table."""
        rw.add(self.conn, repo, "trending", at)
        r = self.conn.execute("SELECT * FROM repo_finds WHERE repo = ?", (repo,)).fetchone()
        with mock.patch.object(repos, "judge", return_value=got or said()), \
                mock.patch.object(repos, "by_name", return_value=gh(repo)):
            rw.look_at(self.conn, self.settings, self.home, self.pool, r, at)
        for k, v in change.items():
            self.conn.execute(f"UPDATE repo_finds SET {k} = ? WHERE id = ?", (v, r["id"]))
        return rw.get(self.conn, r["id"])


class Collect(Watch):
    def setUp(self):
        super().setUp()
        self.conn.execute("DELETE FROM meta WHERE key = 'repos_collected'")
        instagram._save_account(self.conn, "me", {"user_id": "77", "username": "me"})
        self.passes.put(instagram._key("me"), "", "token")
        self.posts = [{"permalink": "https://ig/1", "caption": "A brush", "thumbnail_url": "https://cdn.example/1"}]
        self.lines = {0: ["github.com/ann/brushy#readme"]}

    def go(self, now=NOW, **kw):
        def api(path, token, settings, fields=""):
            self.fields = fields
            return {"business_discovery": {"media": {"data": self.posts}}}

        def read(settings, home, pictures):
            return {p: self.lines.get(int(Path(p).stem), []) for p in pictures}
        return rw.collect(self.settings, self.conn, self.home, now, get=api, read=read, **kw)

    def rows(self):
        return [(r["repo"], r["source"], r["state"]) for r in self.conn.execute("SELECT * FROM repo_finds ORDER BY id")]

    def test_the_covers_and_the_trending_list_each_repo_once(self):
        got = self.go()
        self.assertEqual((got["new"], got["problems"]), (2, []))
        self.assertIn("username(repo.page)", self.fields)
        self.assertIn("thumbnail_url", self.fields)
        self.assertEqual(self.rows(), [("ann/brushy", "trending", "waiting"), ("bob/mixer", "trending", "waiting")])
        self.assertEqual(self.go(NOW + 3600)["new"], 0, "within 4 hours nothing is read again")
        self.posts.append({"permalink": "https://ig/2", "caption": "New", "thumbnail_url": "https://cdn.example/2"})
        self.lines = {0: ["github.com/eve/spray"]}
        self.assertEqual(self.go(NOW + 5 * 3600)["new"], 1)
        self.assertEqual(len(self.net.urls("cdn.example")), 2, "a post is read once")

    def test_a_top_ten_post_names_its_repos_in_the_caption(self):
        self.lines = {}
        self.posts = [{"permalink": "https://ig/9", "media_url": "https://cdn.example/9", "caption":
                       "Top 10 on GitHub\n1. mixer: mixes\n2. brushy: paints\n3. clover: a language"}]
        self.go()
        self.assertEqual([r[0] for r in self.rows()], ["ann/brushy", "bob/mixer", "big/clover"])

    def test_numbered_points_are_not_a_list_of_repos(self):
        self.posts[0]["caption"] = "How it works\n1. Memory: keeps\n2. Skills: knows\n3. Agents: run"
        self.lines = {0: ["github.com/eve/spray"]}
        self.go()
        self.assertEqual([r[0] for r in self.rows()], ["ann/brushy", "bob/mixer", "eve/spray"])
        self.assertEqual(repos.listed(self.posts[0]["caption"]), [])
        self.assertEqual(repos.by_bare_name("eve/spray", []), "eve/spray", "a full name is only confirmed")
        self.assertEqual(repos.by_bare_name("no/body", []), "")

    def test_a_list_whose_names_are_not_clear_is_lost_not_guessed(self):
        self.lines = {}
        self.posts = [{"permalink": "https://ig/9", "media_url": "https://cdn.example/9",
                       "caption": "Top repos\n1. aaa: x\n2. bbb: y\n3. ccc: z"}]
        with mock.patch.object(repos, "by_bare_name", side_effect=["", "", "x/ccc"]):
            self.go()
        self.assertIn((None, "@repo.page", "lost"), self.rows())

    def test_a_picture_or_model_page_that_fails_means_next_time(self):
        self.lines = {0: ["huggingface.co/lab/voice-1"], 1: ["github.com/eve/spray"]}
        self.posts.append({"permalink": "https://ig/2", "caption": "", "thumbnail_url": "https://cdn.example/2"})
        self.net.on("huggingface.co/api/models/lab/voice-1", status=503)
        self.assertIn("503", self.go()["problems"][0])
        self.assertEqual([r[2] for r in self.rows()], ["waiting"] * 2, "nothing lost")
        self.net.on("huggingface.co/api/models/lab/voice-1", status=401)
        self.net.on("cdn.example/2", status=403)
        self.go(NOW + 5 * 3600)
        self.assertEqual([r[2] for r in self.rows()], ["waiting"] * 2 + ["lost"], "the model is gone; post 2 waits")
        self.net.on("cdn.example/2", body=b"picture")
        self.lines = {0: ["github.com/eve/spray"]}
        self.assertEqual(self.go(NOW + 10 * 3600)["new"], 1)
        self.conn.execute("DELETE FROM scout_seen")
        self.lines = {}
        self.go(NOW + 15 * 3600)
        self.assertEqual(rw.counts(self.conn, NOW - DAY, NOW + DAY)["lost"], 2, "the same lost post counts once")

    def test_a_name_many_repos_share_is_never_a_guess(self):
        with mock.patch.object(repos, "_search", return_value=[gh("a/clover", 3000), gh("b/clover", 2500)]):
            self.assertEqual(repos.by_bare_name("clover", []), "")
        self.assertEqual(repos.by_bare_name("skills", ["g/skills", "m/Skills"]), "g/skills")
        self.assertEqual(repos.listed("1. one: a\n2. two: b"), [], "two lines are not a list")

    def test_a_post_without_an_address_is_lost_not_guessed(self):
        self.lines = {}
        self.go()
        self.assertIn((None, "@repo.page", "lost"), self.rows())
        self.assertEqual(rw.counts(self.conn, NOW - DAY, NOW)["lost"], 1)

    def test_a_used_up_limit_means_next_time(self):
        self.lines = {0: ["github.com/old/name"]}
        self.net.on("api.github.com/repos/", status=403)
        got = self.go()
        self.assertIn("403", got["problems"][0])
        self.assertNotIn("lost", [r[2] for r in self.rows()])
        self.net.on("api.github.com/repos/", body=gh("new/name"))
        self.go(NOW + 5 * 3600)
        self.assertIn(("new/name", "@repo.page", "waiting"), self.rows())

    def test_a_models_page(self):
        self.lines = {0: ["huggingface.co/lab/voice-1"]}
        self.net.on("huggingface.co/api/models/lab/voice-1", body={"id": "lab/voice-1", "tags": ["license:mit"]})
        self.go()
        r = self.conn.execute("SELECT * FROM repo_finds WHERE host = 'huggingface'").fetchone()
        self.assertEqual((r["repo"], rw.url(r)), ("lab/voice-1", "https://huggingface.co/lab/voice-1"))

    def test_one_broken_source_never_stops_the_other(self):
        self.net.on("github.com/trending", status=500)
        got = self.go()
        self.assertEqual((got["new"], len(got["problems"])), (1, 1))
        lines = rw.health(self.settings, self.conn, self.home, NOW + 2 * DAY)
        self.assertTrue(any(not ok and "trending can't be read for 2 days" in x for ok, x in lines), lines)
        self.assertFalse(any("trending" in x for ok, x in rw.health(conf(trending=False), self.conn, self.home, NOW + 2 * DAY)))

    def test_the_reader_that_isnt_installed_is_told_as_a_problem(self):
        with self.assertRaisesRegex(RuntimeError, "isn't installed"):
            rw.read_covers(self.settings, self.home, ["a.jpg"])


class Night(Watch):
    def setUp(self):
        super().setUp()
        for i, n in enumerate(("ann/brushy", "bob/mixer", "eve/spray")):
            rw.add(self.conn, n, "trending", NOW - DAY + i)
        self.asked = []

    def judge(self, answers):
        def one(item, readme, caption, have, settings, pool, now, turned=None):
            self.asked.append((item["full_name"], turned))
            got = answers.get(item["full_name"], said(3, step="first look"))
            if isinstance(got, Exception):
                raise got
            return got
        p = mock.patch.object(repos, "judge", one)
        p.start()
        self.addCleanup(p.stop)

    def test_the_longest_waiting_first_and_each_goes_to_its_tier(self):
        self.judge({"ann/brushy": said(8), "bob/mixer": said(6), "eve/spray": {**said(9), "on_hold": True}})
        got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual((got["judged"], got["left"]), (3, 0))
        self.assertEqual([a[0] for a in self.asked], ["ann/brushy", "bob/mixer", "eve/spray"])
        tiers = dict(self.conn.execute("SELECT repo, tier FROM repo_finds").fetchall())
        self.assertEqual(tiers, {"ann/brushy": "message", "bob/mixer": "sunday", "eve/spray": "sunday"})

    def test_a_busy_judge_stops_the_night_and_nothing_is_lost(self):
        self.judge({"bob/mixer": ai.AIError("nvidia: busy")})
        got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual((got["judged"], got["left"]), (1, 2))
        self.assertIn("busy", got["stopped"])

    def test_githubs_limit_stops_it_another_error_only_skips_the_repo(self):
        self.judge({"ann/brushy": net.NetError("timed out"), "bob/mixer": net.NetError("GitHub said HTTP 403")})
        got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual((got["judged"], got["left"]), (0, 3))
        for _ in range(rw.TRIES):
            rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual({r[0] for r in self.conn.execute("SELECT state FROM repo_finds WHERE repo != 'eve/spray'")},
                         {"waiting"}, "never given up within a week")
        for d in range(2):
            rw.night(self.settings, self.conn, self.home, self.pool, NIGHT + 8 * DAY, clock=lambda: NIGHT)
        states = dict(self.conn.execute("SELECT repo, state FROM repo_finds").fetchall())
        self.assertEqual(states, {"ann/brushy": "lost", "bob/mixer": "waiting", "eve/spray": "judged"})

    def test_an_outage_never_empties_the_line(self):
        self.judge({n: net.NetError("HTTP 502") for n in self.exists})
        for d in range(6):
            got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual(got["left"], 3)
        self.assertIn("can't be read", got["stopped"])
        self.assertIsNone(db.get_meta(self.conn, "repos_nights"), "such a night doesn't count for the log")

    def test_a_repo_the_judge_cant_read_never_blocks_the_others(self):
        self.judge({"ann/brushy": ai.AIError("too big")})
        self.assertEqual(rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)["judged"], 0)
        got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual((got["judged"], got["left"]), (2, 1))

    def test_without_cards_it_says_so(self):
        for p in (self.home / "cards" / "projects").glob("*.md"):
            p.unlink()
        rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertIn("no project cards", rw.health(self.settings, self.conn, self.home, NOW + 2 * DAY)[0][1])

    def test_no_new_repo_after_the_time_is_up(self):
        self.judge({})
        ticks = iter([0, 0, 1000, 1000])
        got = rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: next(ticks))
        self.assertEqual((got["judged"], got["stopped"]), (1, "the time is up"))

    def test_a_repo_that_is_gone(self):
        self.exists.clear()
        self.judge({})
        rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual(self.asked, [])
        self.assertEqual({r[0] for r in self.conn.execute("SELECT state FROM repo_finds")}, {"lost"})

    def test_it_judges_only_at_night_and_only_when_on(self):
        self.judge({})
        with mock.patch.object(rw, "collect", return_value={}) as got:
            self.assertNotIn("night", rw.run(self.settings, self.conn, self.home, self.pool, NOW + 7 * 3600))
            self.assertIn("night", rw.run(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT))
            self.assertEqual(rw.run(conf(on=False), self.conn, self.home, self.pool, NIGHT), {})
            self.assertEqual(got.call_count, 2)

    def test_what_he_called_not_useful_reaches_the_judge(self):
        r = self.row("old/thing", said(8), at=NOW - 2 * DAY)
        rw.answer(self.conn, r["id"], "no", NOW - DAY)
        self.judge({})
        rw.night(self.settings, self.conn, self.home, self.pool, NIGHT, clock=lambda: NIGHT)
        self.assertEqual(self.asked[0][1], {"vidur": ["old/thing: Attacks a chat bot"]})


class Morning(Watch):
    def send(self, now):
        """What the timed job does: the due watch's list, then its cards."""
        which = {}
        text = watches.timed(self.settings, self.conn, self.pool, self.home, now, which=which)
        return rw.cards(self.conn, now) if text and which["watch"] == "repos" else []

    def setUp(self):
        super().setUp()
        for w in ("clips", "news", "jobs"):
            watches.change(self.settings, self.conn, w, on=False)

    def test_one_card_per_need_and_never_twice(self):
        self.row("ann/brushy", said(7))
        best = self.row("bob/mixer", said(9))
        self.row("eve/spray", said(8, need="Another need of his."))
        got = self.send(MONDAY)
        self.assertEqual(len(got), 2)
        self.assertIn("bob/mixer", got[0].text)
        self.assertIn("The same need, a little weaker: [ann/brushy](https://github.com/ann/brushy)", got[0].text)
        self.assertEqual([b[1] for row in got[0].keys for b in row][:3],
                         [f"vd:gt:{best['id']}", f"vd:gx:{best['id']}", f"vd:gl:{best['id']}"])
        self.assertEqual(self.send(MONDAY + DAY), [])

    def test_a_need_that_had_a_message_waits_for_sunday(self):
        self.row("ann/brushy", said(8), sent_at=NOW - 3 * DAY)
        self.row("bob/mixer", said(9))
        self.assertEqual(self.send(MONDAY), [])
        self.assertEqual([r["repo"] for r in rw.for_sunday(self.conn, MONDAY)], ["bob/mixer"])
        self.assertEqual(rw.why_sunday(rw.for_sunday(self.conn, MONDAY)[0]), "you already had a message for this need")

    def test_the_card_says_what_he_has_the_catch_and_the_first_step(self):
        text = rw.text_of(self.row())
        for part in ("For Vidur · size of the gain 8 of 10", "What gets better: Finds holes", "You use now: nothing yet",
                     "The catch: Only English.", "First step: Run it once.", "50 stars · licence MIT",
                     "from GitHub's trending list", "https://github.com/ann/brushy"):
            self.assertIn(part, text)
        self.assertIn("The need: A tool that attacks", text)
        old = said(3, step="first look")
        old["look"]["under"] = "Tried or looked at, and rejected"
        self.assertIn("On the project's card: A tool that attacks", rw.text_of(self.row("bob/mixer", old)))

    def test_the_sunday_list_with_its_line(self):
        self.row("ann/brushy", said(6))
        self.row("bob/mixer", {**said(8, project="tulika"), "on_hold": True})
        self.row("eve/spray", {**said(3, step="first look"), "look": {"verdict": "HAVE", "project": "vidur"}})
        self.assertEqual(self.send(MONDAY), [], "only on Sundays")
        self.conn.execute("DELETE FROM meta WHERE key LIKE 'watch_%'")
        watches.change(self.settings, self.conn, "clips", on=False)
        got = self.send(SUNDAY)
        self.assertEqual(len(got), 1)
        self.assertIn("1. [bob/mixer](https://github.com/bob/mixer) · Tulika AI · Tulika AI is on hold", got[0].text)
        self.assertIn("· a smaller gain", got[0].text)
        self.assertIn("3 repos looked at in 7 days: 0 good enough for a message, 2 for a Sunday list. The rest: 1 you "
                      "already have as good or better.", got[0].text)
        self.assertEqual([b[0] for b in got[0].keys[0]], ["1", "2"])

    def test_the_log_days_send_nothing(self):
        self.settings = conf(log_only=True)
        self.row("ann/brushy", said(9))
        self.assertEqual(self.send(SUNDAY), [])
        self.assertIsNone(rw.get(self.conn, 1)["sent_at"])
        log = rw.log_text(self.settings, self.conn, NOW)
        self.assertIn("log only", log)
        self.assertIn("MESSAGE #1 ann/brushy", log)
        self.assertIn("only writes to its log", rw.overview(self.settings, self.conn, NOW).text)
        self.settings = conf()
        self.assertEqual(len(self.send(SUNDAY + DAY)), 1, "what waited goes out when it is switched on")

    def test_at_most_three_a_morning(self):
        self.exists |= {"d/d", "e/e"}
        for i, n in enumerate(sorted(self.exists)):
            self.row(n, said(8, need=f"Need number {i} of his project."))
        self.assertEqual([len(self.send(MONDAY + d * DAY)) for d in range(3)], [3, 2, 0])

    def test_nothing_new_is_normal_for_the_health_card(self):
        for d in range(3):
            self.send(MONDAY + d * DAY)
        self.assertEqual(health.scouts(self.conn), [])


class Answers(Watch):
    def tap(self, data, now=NOW):
        return buttons.tap(self.settings, self.conn, self.home, data, now)

    def test_make_it_a_task(self):
        n = self.row()["id"]
        r = self.tap(f"vd:gt:{n}")
        self.assertIn("Claude Code", r.toast)
        self.assertEqual(r.keys, [[("✅ On Claude's list", buttons.OK)]])
        self.assertIn("ann/brushy", rw.tasks_text(self.conn))
        self.assertEqual(self.tap(f"vd:gx:{n}").toast, "Already answered.", "the first answer stays")
        self.assertIn("a task now", rw.command(self.settings, self.conn, self.home, self.pool, f"done {n}", NOW))
        self.assertIn("No find", rw.tasks_text(self.conn))

    def test_later_comes_again_on_a_sunday(self):
        n = self.row(sent_at=NOW)["id"]
        self.tap(f"vd:gl:{n}")
        rows = rw.for_sunday(self.conn, NOW + DAY)
        self.assertEqual([(r["id"], rw.why_sunday(r)) for r in rows], [(n, "you said later")])
        self.row("bob/mixer", said(9))
        self.assertEqual(rw.ready(self.conn, NOW + DAY), [], "the same need still had its message")
        rw.sent(self.conn, [{"sunday": [r["id"] for r in rw.for_sunday(self.conn, NOW + DAY)]}], NOW + DAY)
        self.assertEqual(rw.for_sunday(self.conn, NOW + 2 * DAY), [])
        self.assertTrue(rw.keys(rw.get(self.conn, n)), "its card still has the buttons")

    def test_the_other_finds_keep_their_buttons(self):
        a, b = self.row(sent_at=NOW)["id"], self.row("bob/mixer", said(7), sent_at=NOW)["id"]
        self.assertEqual(self.tap(f"vd:gx:{a}").keys, [[("✖ Not useful, noted", buttons.OK)], [("mixer", f"vd:go:{b}")]])

    def test_open_a_card_and_an_old_button(self):
        n = self.row()["id"]
        self.assertIn("ann/brushy", self.tap(f"vd:go:{n}").send[0].text)
        self.assertTrue(self.tap("vd:go:999").alert)

    def test_a_link_he_sends_is_always_answered(self):
        go = lambda x: rw.command(self.settings, self.conn, self.home, self.pool, x, NOW)    # noqa: E731
        with mock.patch.object(repos, "judge", return_value=said(3, step="doubter")):
            c = go("check https://github.com/eve/spray")
        self.assertIn("Not worth your time.", c.text)
        self.assertIn("Why not: Finds holes.", c.text)
        self.assertEqual(c.keys, [])
        with mock.patch.object(repos, "judge", return_value=said(8)):
            self.assertIn("Worth it.", go("https://github.com/ann/brushy").text)
        self.assertEqual(rw.ready(self.conn, NOW), [], "he has it already")
        with mock.patch.object(repos, "judge", side_effect=ai.AIError("busy")):
            self.assertIn("on the list for tonight", go("check github.com/bob/mixer").text)
        self.assertIn("no public repo", go("check https://github.com/no/body").text)
        self.assertIn("Which one?", go("check"))

    def test_the_overview(self):
        n = self.row()["id"]
        c = rw.overview(self.settings, self.conn, NOW)
        self.assertIn(f"#{n} ann/brushy · Vidur, 8 of 10", c.text)
        self.assertEqual(c.keys, [[(f"#{n}", f"vd:go:{n}")]])
        self.assertIn("Repo watch", watches.list_text(self.settings, self.conn, NOW))


class HealthLines(Watch):
    def test_a_project_newer_than_its_card(self):
        self.conn.execute("INSERT INTO github_repos (repo, day, release) VALUES ('ClipKaro', '2027-01-10', 'v3.5.0 2027-01-09')")
        lines = [x for ok, x in rw.health(self.settings, self.conn, self.home, NOW) if not ok]
        self.assertEqual(lines, ["Repo watch: ClipKaro is at 3.5.0, its card is from 3.4.1: ask Claude to update the card."])
        self.conn.execute("UPDATE github_repos SET release = 'v3.4.1 2027-01-01'")
        self.assertEqual(rw.health(self.settings, self.conn, self.home, NOW)[0][0], True)

    def test_the_end_of_the_log_days_is_told_once(self):
        db.set_meta(self.conn, "repos_nights", ["2027-01-07", "2027-01-08", "2027-01-09"])
        quiet = conf(log_only=True)
        self.assertIn("read the repo watch log", rw.health(quiet, self.conn, self.home, NOW)[0][1])
        self.assertTrue(rw.health(quiet, self.conn, self.home, NOW)[0][0])

    def test_a_judge_that_never_gets_through(self):
        rw.add(self.conn, "ann/brushy", "trending", NOW - 3 * DAY)
        self.assertIn("some wait since 3 days", rw.health(self.settings, self.conn, self.home, NOW)[0][1])
        self.row("bob/mixer", at=NOW - 3600)
        self.assertTrue(rw.health(self.settings, self.conn, self.home, NOW)[0][0], "a long line that moves is fine")
        self.assertEqual(rw.health(conf(on=False), self.conn, self.home, NOW), [])

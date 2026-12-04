"""Step 3, the business side: goals, the monetisation tracker, the scoreboard, GitHub, read-only Instagram and the
Sunday review."""
import datetime as dt
import json
import urllib.parse

from vidur import db, goals, instagram, monetise, review, scoreboard
from vidur.collect import github
from vidur.publish import drafts

from .helpers import DAY, NOW, OWN, Base, fake_groq, niche_settings, pool, seed_niche, seed_video

END = dt.date(2027, 1, 8)                    # Google's newest day for NOW (Sun 10 Jan 2027, 06:30 in India)


def private(conn, days=60, kind="shorts", value=1000, minutes=0, gained=3, lost=1):
    for n in range(days):
        day = (END - dt.timedelta(days=n)).isoformat()
        conn.execute("INSERT OR REPLACE INTO own_daily (channel_id, day, content, views, engaged_views, minutes) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (OWN, day, kind, 1500, value, minutes))
        conn.execute("INSERT OR REPLACE INTO own_subs (channel_id, day, gained, lost, views) VALUES (?, ?, ?, ?, ?)",
                     (OWN, day, gained, lost, 1500))
    conn.commit()


class Goals(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)

    def test_defaults_are_the_plans_targets_counted_sunday_to_saturday(self):
        seed_video(self.conn, "s-1", OWN, kind="short", age_days=0.1)        # Sunday morning: this week
        seed_video(self.conn, "s-0", OWN, kind="short", age_days=1)          # Saturday: last week
        self.conn.commit()
        self.assertEqual(goals.week(NOW, self.s.tz), (dt.date(2027, 1, 10), dt.date(2027, 1, 16)))
        text = goals.text(self.s, self.conn, NOW)
        self.assertIn("this week (Sun 10 Jan – Sat 16 Jan), 6 days left", text)
        self.assertIn("1. Riya Cooks: 7 Shorts a week — 1 of 7 · 6 left", text)
        self.assertIn("2. Riya Cooks: 2 long videos a week — 0 of 2 · 2 left", text)
        self.assertIn("Vidur set these goals from your plan", text)

    def test_a_new_goal_replaces_the_same_kind_and_keeps_the_rest(self):
        reply = goals.command(self.s, self.conn, "riya: 5 shorts a week", NOW)
        self.assertIn("Saved: Riya Cooks: 5 Shorts a week.", reply)
        names = [goals.name(self.s, g) for g in goals.saved(self.s, self.conn)]
        self.assertEqual(names, ["Riya Cooks: 2 long videos a week", "Riya Cooks: 5 Shorts a week"])
        goals.command(self.s, self.conn, "cooking: 3 streams a week", NOW)
        self.assertIn("Riya Cooks: 3 streams a week", [goals.name(self.s, g) for g in goals.saved(self.s, self.conn)])

    def test_words_are_kept_and_posts_are_counted_from_drafts(self):
        reply = goals.command(self.s, self.conn, "Hindi dubbing seekhna", NOW)
        self.assertIn("Vidur can't count this one", reply)
        self.assertIn("Hindi dubbing seekhna — Vidur can't count this", reply)
        goals.command(self.s, self.conn, "telegram: 2 posts a week", NOW)
        d = drafts.add(self.conn, "hello", made_by="vidur", now=NOW)
        self.conn.execute("UPDATE drafts SET state = 'posted', posted_at = ? WHERE id = ?", (NOW, d))
        self.assertIn("Telegram channel: 2 posts a week — 1 of 2 · 1 left", goals.text(self.s, self.conn, NOW))
        self.assertIsNone(goals.parse(self.s, self.conn, "riya: 3 posts a week")["kind"],
                          "a YouTube channel has no 'posts': kept as words, never counted wrong")

    def test_drop(self):
        reply = goals.command(self.s, self.conn, "drop 2", NOW)
        self.assertIn("Removed: Riya Cooks: 2 long videos a week.", reply)
        self.assertEqual(len(goals.saved(self.s, self.conn)), 1)
        self.assertIn("Goal 9 not found", goals.command(self.s, self.conn, "drop 9", NOW))


class Tracker(Base):
    def test_reach_day_lets_old_days_leave_the_window(self):
        newest = dt.date(2027, 1, 1)
        series = {newest - dt.timedelta(days=n): 10.0 for n in range(10)}            # 100 in the window now
        self.assertEqual(monetise.reach_day(series, newest, 5, 90, 100), newest, "already there")
        self.assertEqual(monetise.reach_day(series, newest, 5, 90, 150), newest + dt.timedelta(days=10))
        old = {newest - dt.timedelta(days=80 + n): 10.0 for n in range(10)}          # all of it leaves in 10 days
        self.assertIsNone(monetise.reach_day(old, newest, 0, 90, 150), "nothing coming in: never")
        self.assertEqual(monetise.reach_day(old, newest, 10, 90, 150), newest + dt.timedelta(days=15),
                         "the first 10 days only make up for what leaves")

    def test_the_tracker_text(self):
        s = niche_settings()
        seed_niche(self.conn)
        self.conn.execute("UPDATE channels SET subscribers = 985 WHERE id = ?", (OWN,))
        private(self.conn)
        text = monetise.text(s, self.conn, NOW)
        self.assertIn("Vidur · monetise tracker · Sun 10 Jan (Google data up to Fri 8 Jan)", text)
        self.assertIn("1. RIYA COOKS · Shorts focus", text)
        self.assertIn("Subscribers 985 of 1,000 · +2 a day → about 18 Jan at this pace (before 1 Feb).", text)
        self.assertIn("Shorts views (90 days) 60 hazaar of 1 crore (0.6%) · 1,000 a day → not within 3 years at this "
                      "pace.", text, "90 days of 1,000 a day is never 1 crore")
        self.assertIn("By 1 Feb (22 days): not at this pace. Needed: 4.1 lakh Shorts views a day (the Shorts views "
                      "path is closer; 414 times today's pace).", text)
        self.assertIn("First level (fan funding", text)


class Board(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)

    def test_the_last_seven_days(self):
        seed_video(self.conn, "hit", OWN, views=5000, kind="short", age_days=5, title="Paneer in 30 seconds")
        seed_video(self.conn, "flop", OWN, views=200, kind="short", age_days=4, title="Dal again")
        seed_video(self.conn, "young", OWN, views=10, kind="short", age_days=1, title="Too young to judge")
        private(self.conn, days=14)
        self.conn.commit()
        text = scoreboard.text(self.s, self.conn, NOW)
        self.assertIn("Vidur · scoreboard · last 7 days (Sun 3 Jan – Sat 9 Jan)", text)
        self.assertIn("Upload: 3 Shorts.", text)
        self.assertIn("views could not be counted", text, "no notes of each video from before the 7 days")
        self.assertIn("Google (2 Jan–8 Jan): 10 hazaar views (+0%)", text)
        self.assertIn("Best: \"Paneer in 30 seconds\" · Short · 5.0x normal · https://youtu.be/hit", text)
        self.assertIn("Weakest: \"Dal again\" · Short · 0.2x normal", text)
        self.assertNotIn("Too young", text, "a video needs 3 days before it is judged")
        self.assertIn("INSTAGRAM\nNot connected yet", text)
        self.assertNotIn("GITHUB", text, "no GitHub name in the settings: no section")

    def test_github(self):
        self.s.data["business"] = {"github_user": "someone"}
        self.net.on("api.github.com/users/someone/repos", body=[
            {"name": "tool", "full_name": "someone/tool", "stargazers_count": 12, "forks_count": 2, "fork": False},
            {"name": "copy", "full_name": "someone/copy", "stargazers_count": 99, "fork": True}])
        self.net.on("repos/someone/tool/releases/latest", body={"tag_name": "v1.2", "published_at": "2027-01-05T10:00:00Z"})
        self.assertEqual(github.collect(self.s, self.conn, NOW), {"repos": 1, "problems": []})
        self.assertEqual(github.collect(self.s, self.conn, NOW), {"note": "already read today"})
        self.assertEqual(len(self.net.urls("users/someone")), 1, "once a day")
        self.conn.execute("INSERT INTO github_repos (repo, day, stars, forks) VALUES ('tool', '2027-01-02', 9, 2)")
        text = scoreboard.text(self.s, self.conn, NOW)
        self.assertIn("GITHUB\n1 public repos, 12 stars (+3 in 7 days).\n- tool: 12 stars, 2 forks · newest release "
                      "v1.2 2027-01-05", text)
        self.assertNotIn("copy", text, "forks of other people's projects are not his")


LOGIN = ("https://www.facebook.com/v26.0/dialog/oauth?client_id=123&display=page&extras=%7B%22setup%22%3A1%7D"
         "&redirect_uri=https%3A%2F%2Fexample.org%2Fvidur%2F&response_type=code&config_id=999&state=dashboard")


class Instagram(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.s.data["instagram"]["login_url"] = LOGIN
        self.env = {"INSTAGRAM_APP_ID": "123", "INSTAGRAM_APP_SECRET": "app-secret-xyz"}
        self.net.on("graph.facebook.com/v26.0/oauth/access_token", body={"access_token": "SUAT-tok"})
        self.net.on("graph.facebook.com/v26.0/me/assigned_instagram_accounts",
                    body={"data": [{"id": "77", "username": "riya.cooks"}]})
        self.net.on("graph.facebook.com/v26.0/77?", body={"id": "77", "username": "riya.cooks", "followers_count": 900,
                                                         "media_count": 40})

    def sign_in(self, answers=()):
        said, more = [], list(answers)

        def ask(prompt):
            said.append(prompt)
            if "paste it here" not in prompt:
                return more.pop(0)
            url = next(x for x in said if "dialog/oauth" in x).strip()
            state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["state"][0]
            return f"https://example.org/vidur/?code=CODE1&state={state}#_"
        got = instagram.connect(self.s, self.conn, None, "riyacooks", ask=ask, say=said.append, now=NOW,
                                environ=self.env)
        return got, said

    def test_sign_in_starts_from_his_login_url_and_keeps_the_pass_only_in_the_store(self):
        got, said = self.sign_in()
        self.assertEqual(got, {"user_id": "77", "username": "riya.cooks", "since": NOW, "read_at": None,
                               "login": "unified"})
        self.assertEqual(self.passes.data, {"instagram:riyacooks": "SUAT-tok"})
        self.assertNotIn("SUAT-tok", json.dumps(instagram.accounts(self.conn)))
        self.assertFalse(any("tok" in x or "app-secret" in x for x in said), "no pass or secret on screen")
        auth = next(x for x in said if "dialog/oauth" in x).strip()
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(auth).query)
        self.assertNotEqual(q["state"], ["dashboard"], "Vidur's own check value replaces the dashboard's")
        self.assertEqual((q["config_id"], q["client_id"], q["extras"], q["display"], q["response_type"]),
                         (["999"], ["123"], ['{"setup":1}'], ["page"], ["code"]), "every other part kept as Meta gave it")
        self.assertTrue(auth.startswith("https://www.facebook.com/v26.0/dialog/oauth?"))
        self.assertTrue(any("https://example.org/vidur/ and may show a 'not found' page" in x for x in said))
        token_call = self.net.calls[0]
        self.assertTrue(token_call["url"].startswith("https://graph.facebook.com/v26.0/oauth/access_token?"),
                        "the version comes from his Login URL")
        self.assertEqual({k: token_call["query"][k] for k in ("client_id", "redirect_uri", "code")},
                         {"client_id": "123", "redirect_uri": "https://example.org/vidur/", "code": "CODE1"})
        self.assertFalse(any("graph.instagram.com" in u or "api.instagram.com" in u for u in self.net.urls()))
        with self.assertRaises(instagram.InstagramError):
            instagram.code_from("https://example.org/vidur/?code=X&state=wrong", "right")
        with self.assertRaises(instagram.InstagramError):
            instagram.code_from("https://example.org/vidur/?error=access_denied&state=right", "right")

    def test_the_account_is_found_through_pages_when_not_assigned(self):
        self.net.on("me/assigned_instagram_accounts", status=400, body={"error": {"message": "Unknown path"}})
        self.net.on("me/accounts", body={"data": [{"id": "P1"}, {"id": "P2", "instagram_business_account":
                                                                 {"id": "77", "username": "riya.cooks"}}]})
        got, _ = self.sign_in()
        self.assertEqual(got["user_id"], "77")

    def test_a_refused_code_shows_metas_reason_without_the_secret(self):
        self.net.on("graph.facebook.com/v26.0/oauth/access_token", status=400, body={"error": {
            "message": "Error validating verification code. Please make sure your redirect_uri is identical"}})
        with self.assertRaises(instagram.InstagramError) as e:
            self.sign_in()
        self.assertIn("HTTP 400: Error validating verification code", str(e.exception))
        self.assertNotIn("app-secret", str(e.exception))

    def test_several_accounts_ask_which_one(self):
        self.net.on("me/assigned_instagram_accounts", body={"data": [{"id": "66", "username": "other.page"},
                                                                     {"id": "77", "username": "riya.cooks"}]})
        got, said = self.sign_in(answers=["@Riya.Cooks"])
        self.assertEqual(got["user_id"], "77")
        self.assertTrue(any("2 Instagram accounts: @other.page, @riya.cooks" in x for x in said))
        with self.assertRaises(instagram.InstagramError):
            self.sign_in(answers=["nobody"])

    def test_a_missing_login_url_or_redirect_says_where_to_get_it(self):
        self.s.data["instagram"]["login_url"] = ""
        with self.assertRaises(instagram.InstagramError) as e:
            self.sign_in()
        self.assertIn("API setup with Unified login", str(e.exception))
        self.s.data["instagram"]["login_url"] = "https://www.facebook.com/v26.0/dialog/oauth?client_id=123&config_id=9"
        with self.assertRaises(instagram.InstagramError) as e:
            self.sign_in()
        self.assertIn("save a Redirect URL", str(e.exception))
        self.assertEqual(self.net.calls, [])

    def test_the_version_set_wins_then_the_login_urls_then_the_default(self):
        self.assertEqual(instagram.version(self.s), "v26.0")
        self.s.data["instagram"]["api_version"] = "v27.0"
        self.assertEqual(instagram.version(self.s), "v27.0")
        self.assertEqual(instagram.version(niche_settings()), "v25.0")

    def test_collect_reads_days_and_posts_once_a_day(self):
        self.sign_in()
        self.net.on("/77/insights", body={"data": [{"name": "views", "total_value": {"value": 500}},
                                                   {"name": "reach", "total_value": {"value": 300}}]})
        self.net.on("/77/media", body={"data": [
            {"id": "m1", "caption": "Paneer reel", "media_product_type": "REELS", "media_type": "VIDEO",
             "permalink": "https://www.instagram.com/reel/m1/", "timestamp": "2027-01-07T10:00:00+0000"},
            {"id": "m0", "caption": "old", "timestamp": "2026-11-01T10:00:00+0000"}]})
        self.net.on("/m1/insights", body={"data": [{"name": "views", "values": [{"value": 4200}]},
                                                   {"name": "reach", "values": [{"value": 3000}]},
                                                   {"name": "ig_reels_avg_watch_time", "values": [{"value": 6500}]}]})
        got = instagram.collect(self.s, self.conn, None, NOW)
        self.assertEqual(got, {"accounts": 1, "posts": 1, "problems": []})
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM ig_daily WHERE views = 500").fetchone()[0], 28)
        row = self.conn.execute("SELECT views, avg_watch_s, kind FROM ig_media WHERE id = 'm1'").fetchone()
        self.assertEqual(tuple(row), (4200, 6.5, "reel"))
        self.assertTrue(all("access_token=SUAT-tok" in u for u in self.net.urls("/77")))
        self.assertTrue(all(u.startswith("https://graph.facebook.com/v26.0/") for u in self.net.urls("/77")))
        calls = len(self.net.calls)
        self.assertEqual(instagram.collect(self.s, self.conn, None, NOW + 3600)["accounts"], 0, "read once a day")
        self.assertEqual(len(self.net.calls), calls)
        text = scoreboard.text(self.s, self.conn, NOW)
        self.assertIn("- Riya Cooks (@riya.cooks): 3,500 views (+0%), reach 2,100; followers 900; 1 post.", text)
        self.assertIn("Best: \"Paneer reel\" · 4,200 views · https://www.instagram.com/reel/m1/", text)

    def test_no_insights_permission_keeps_followers_and_posts_and_says_how_to_fix_it(self):
        self.sign_in()
        refused = {"error": {"message": "(#10) Application does not have permission for this action", "code": 10}}
        self.net.on("/insights", status=403, body=refused)
        self.net.on("/77/media", body={"data": [
            {"id": "m1", "caption": "Paneer reel", "media_product_type": "REELS", "like_count": 40,
             "comments_count": 6, "permalink": "https://www.instagram.com/reel/m1/",
             "timestamp": "2027-01-07T10:00:00+0000"}]})
        got = instagram.collect(self.s, self.conn, None, NOW)
        self.assertEqual((got["accounts"], got["posts"]), (1, 1))
        self.assertEqual(len(got["problems"]), 1)
        self.assertIn("Add instagram_manage_insights to the login configuration", got["problems"][0])
        self.assertEqual(len(self.net.urls("/insights")), 1, "asked once, not once per day and metric")
        row = self.conn.execute("SELECT likes, comments FROM ig_media WHERE id = 'm1'").fetchone()
        self.assertEqual(tuple(row), (40, 6))
        self.assertEqual(self.conn.execute("SELECT followers FROM ig_daily WHERE followers IS NOT NULL").fetchone()[0],
                         900)

    def test_a_refused_metric_set_is_asked_one_by_one(self):
        self.sign_in()

        def answer(call):
            from vidur import net
            m = call["query"]["metric"]
            if "," in m or m == "accounts_engaged":
                return net.Response(400, json.dumps({"error": {"message": "invalid metric", "code": 100}}).encode())
            return net.Response(200, json.dumps({"data": [{"name": m, "total_value": {"value": 7}}]}).encode())
        self.net.on("/77/insights", answer)
        self.net.on("/77/media", body={"data": []})
        self.assertEqual(instagram.collect(self.s, self.conn, None, NOW)["problems"], [])
        row = self.conn.execute("SELECT views, reach, engaged FROM ig_daily WHERE views IS NOT NULL LIMIT 1").fetchone()
        self.assertEqual(tuple(row), (7, 7, None))

    def test_remove_deletes_the_pass(self):
        self.sign_in()
        self.assertEqual(instagram.remove(self.s, self.conn, None, "riyacooks"), "riya.cooks")
        self.assertEqual(self.passes.data, {})


class Review(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)

    def test_the_week_that_ended(self):
        for n in range(3):
            seed_video(self.conn, f"s{n}", OWN, kind="short", age_days=1 + n)       # Sat, Fri, Thu: last week
        seed_video(self.conn, "l0", OWN, kind="long", age_days=0.1)                # this week: not counted
        days = [(dt.date(2027, 1, 3) + dt.timedelta(days=n)).isoformat() for n in range(7)]
        db.set_meta(self.conn, "week_plan:2027-01-03", {"made_at": 0, "days": days, "channels": {"riyacooks": [
            {"id": "C1", "kind": "short", "post": ["2027-01-04", "13:00"], "make": []},
            {"id": "C2", "kind": "long", "post": ["2027-01-06", "19:00"], "make": []}]}})
        private(self.conn)
        self.conn.commit()
        text = review.text(self.s, self.conn, now=NOW, use_ai=False)
        self.assertTrue(text.startswith("Vidur · weekly business review · Sun 3 Jan – Sat 9 Jan\n"))
        self.assertIn("GOALS: 0 of 2 met\n✗ Riya Cooks: 7 Shorts a week: 3 of 7\n✗ Riya Cooks: 2 long videos a week: "
                      "0 of 2", text)
        self.assertIn("Riya Cooks: planned 1 Short + 1 long; posted 3 Shorts.", text)
        self.assertIn("1. RIYA COOKS\nUpload: 3 Shorts.", text)
        self.assertIn("MONETISE (by 1 Feb 2027)\nRiya Cooks: By 1 Feb (22 days): not at this pace.", text)
        self.assertIn("Vidur's hit rate", text)
        self.assertLess(len(text), 3901)

    def test_no_plan_and_the_decision_line(self):
        self.s.data["ai"]["advisor"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        answers = iter(["Decision: stay on Shorts or start long videos? Stay on Shorts: the goal of 2 long ended at 0.",
                        "Decision: post 50 Shorts.", "Decision: post 60 Shorts."])
        asked = fake_groq(self.net, lambda system, prompt: next(answers))
        text = review.text(self.s, self.conn, pool(self.conn), NOW)
        self.assertIn("There was no Saturday plan", text)
        self.assertIn("Sat 9 Jan\n\nDecision: stay on Shorts or start long videos?", text)
        system = asked[0]["messages"][0]["content"]
        self.assertIn("ONE decision", system)
        self.assertIn('Start the first line with "Decision:"', system)
        self.assertIn('plain English, addressed to him as "you"', system)
        text = review.text(self.s, self.conn, pool(self.conn), NOW + 1)
        self.assertNotIn("50 Shorts", text, "a number the review doesn't have: the line is dropped")

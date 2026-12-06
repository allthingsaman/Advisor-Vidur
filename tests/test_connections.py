"""The read-only YouTube connection: signing in, what is refused, where the pass is kept, and reading the numbers."""
import datetime as dt
import io
import json
import os
import stat
import tempfile
import urllib.parse
from pathlib import Path

from vidur import cli, collect, connections, db, net
from vidur.collect import analytics

from .helpers import NOW, OWN, W1, Base, niche_settings, seed_niche

ENV = {"GOOGLE_OAUTH_CLIENT_ID": "1234-fake.apps.googleusercontent.com", "GOOGLE_OAUTH_CLIENT_SECRET": "GOCSPX-fakeFAKEfake"}
REFRESH, ACCESS = "1//refreshFAKEfakeFAKE", "ya29.accessFAKEfakeFAKE"
SECRETS = (REFRESH, ACCESS, ENV["GOOGLE_OAUTH_CLIENT_SECRET"])


class FakeGoogle:
    """A pretend Google: the sign-in exchange, "which channel is this", the reports and the bulk-report jobs."""

    def __init__(self, fake_net, channel=OWN, name="Riya Cooks"):
        self.channel, self.name = channel, name
        self.scope = " ".join(connections.SCOPES)
        self.tokens: list[dict] = []
        self.revoked: list[str] = []
        self.reports: list[dict] = []
        self.refuse_engaged = False
        self.ended = False
        self.jobs: list[dict] = []
        self.files: dict[str, str] = {}
        fake_net.on("oauth2.googleapis.com/token", self._token)
        fake_net.on("oauth2.googleapis.com/revoke", self._revoke)
        fake_net.on("youtube/v3/channels?part=id,snippet&mine=true", self._mine)
        fake_net.on("youtubeanalytics.googleapis.com/v2/reports", self._report)
        fake_net.on("youtubereporting.googleapis.com/v1/", self._reporting)
        fake_net.on("files.example/", lambda call: net.Response(200, self.files[call["url"]].encode()))

    @staticmethod
    def _json(obj, status=200):
        return net.Response(status, json.dumps(obj).encode())

    def _token(self, call):
        form = dict(urllib.parse.parse_qsl(call["body"].decode()))
        self.tokens.append(form)
        if form["grant_type"] == "refresh_token" and self.ended:
            return self._json({"error": "invalid_grant", "error_description": "Token has been expired or revoked."}, 400)
        out = {"access_token": ACCESS, "expires_in": 3599, "scope": self.scope, "token_type": "Bearer"}
        if form["grant_type"] == "authorization_code":
            out["refresh_token"] = REFRESH
        return self._json(out)

    def _revoke(self, call):
        self.revoked.append(dict(urllib.parse.parse_qsl(call["body"].decode()))["token"])
        return self._json({})

    def _mine(self, call):
        assert call["headers"]["Authorization"] == f"Bearer {ACCESS}"
        return self._json({"items": [{"id": self.channel, "snippet": {"title": self.name}}] if self.channel else []})

    def _report(self, call):
        q = call["query"]
        self.reports.append(q)
        assert q["ids"] == "channel==MINE" and call["headers"]["Authorization"] == f"Bearer {ACCESS}"
        dims, metrics = q.get("dimensions", ""), q["metrics"].split(",")
        if self.refuse_engaged and "engagedViews" in metrics:
            return self._json({"error": {"code": 400, "message": "The query is not supported."}}, 400)
        start, end = dt.date.fromisoformat(q["startDate"]), dt.date.fromisoformat(q["endDate"])
        days = [(start + dt.timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
        value = {"views": 100, "engagedViews": 80, "estimatedMinutesWatched": 60, "averageViewDuration": 30,
                 "likes": 5, "comments": 1, "shares": 2, "subscribersGained": 3, "subscribersLost": 1,
                 "averageViewPercentage": 45.5}
        if dims == "day,creatorContentType":
            rows = [[d, c] + [value[m] for m in metrics] for d in days for c in ("SHORTS", "VIDEO_ON_DEMAND", "LIVE_STREAM")]
        elif dims == "day":
            rows = [[d] + [value[m] for m in metrics] for d in days]
        elif dims == "day,insightTrafficSourceType":
            rows = [[d, s] + [value[m] for m in metrics] for d in days for s in ("YT_SEARCH", "SHORTS")]
        elif dims == "video":
            assert q["sort"] == "-estimatedMinutesWatched" and q["maxResults"] == "200"
            rows = [[v] + [value[m] for m in metrics] for v in ("own-vid-1", "own-vid-2")]
        else:
            return self._json({"error": {"code": 400, "message": "unknown report"}}, 400)
        return self._json({"columnHeaders": [{"name": n} for n in dims.split(",") + metrics], "rows": rows})

    def _reporting(self, call):
        path = urllib.parse.urlsplit(call["url"]).path.split("/v1/")[1]
        if path == "reportTypes":
            return self._json({"reportTypes": [{"id": "channel_basic_a3"}, {"id": "channel_reach_basic_a1"}]})
        if path == "jobs" and call["method"] == "POST":
            job = {"id": "job-1", **json.loads(call["body"])}
            self.jobs.append(job)
            return self._json(job)
        if path == "jobs":
            return self._json({"jobs": self.jobs})
        return self._json({"reports": [{"id": name, "createTime": name, "downloadUrl": url}
                                       for name, url in sorted((u.rsplit("/", 1)[1], u) for u in self.files)]})


def asker(state_from_url=True, **answer):
    """Stands in for the browser: "the owner pressed Allow" and Google sent this back."""
    def ask(build):
        url = build("http://127.0.0.1:5555")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        ask.query = query
        return {"code": "one-time-code", "state": query["state"] if state_from_url else "someone-else", **answer}
    return ask


class SigningIn(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings()
        self.google = FakeGoogle(self.net)

    def connect(self, ask=None):
        return connections.connect(self.s, self.conn, None, ask=ask or asker(), say=lambda line: None, now=NOW, environ=ENV)

    def test_a_sign_in_for_my_own_channel_is_kept_in_the_password_store_only(self):
        ask = asker()
        self.assertEqual(self.connect(ask), {"id": OWN, "name": "Riya Cooks", "replies": False})
        self.assertEqual(self.passes.data, {OWN: REFRESH})
        for secret in SECRETS:
            dump = "\n".join(self.conn.iterdump())
            self.assertNotIn(secret, dump, "no pass and no secret is ever in the database")
        q = ask.query
        self.assertEqual(q["scope"].split(), list(connections.SCOPES))
        self.assertTrue(all(s.endswith("readonly") for s in q["scope"].split()), "read-only permissions, nothing else")
        self.assertEqual((q["code_challenge_method"], q["access_type"], q["redirect_uri"]),
                         ("S256", "offline", "http://127.0.0.1:5555"))
        sent = self.google.tokens[0]
        self.assertEqual((sent["code"], sent["redirect_uri"], len(sent["code_verifier"]) >= 43),
                         ("one-time-code", "http://127.0.0.1:5555", True))
        status = connections.status(self.s, self.conn, None)[0]
        self.assertEqual((status["connected"], status["since"]), (True, NOW))

    def test_a_channel_that_is_not_mine_is_refused_and_its_pass_cancelled(self):
        self.google.channel, self.google.name = W1, "Tadka Lab"
        with self.assertRaises(connections.ConnectError) as e:
            self.connect()
        self.assertIn("\"Tadka Lab\", which is not one of your channels", str(e.exception))
        self.assertEqual(self.passes.data, {})
        self.assertEqual(self.google.revoked, [REFRESH])

    def test_an_answer_from_another_page_is_refused(self):
        with self.assertRaises(connections.ConnectError) as e:
            self.connect(asker(state_from_url=False))
        self.assertIn("did not come from the sign-in page", str(e.exception))
        self.assertEqual(self.google.tokens, [], "the code is never even sent to Google")

    def test_saying_no_on_googles_page_and_unticked_boxes(self):
        with self.assertRaises(connections.ConnectError) as e:
            self.connect(asker(error="access_denied"))
        self.assertIn("access_denied", str(e.exception))
        self.google.scope = connections.SCOPES[1]            # the owner left one box unticked
        with self.assertRaises(connections.ConnectError) as e:
            self.connect()
        self.assertIn("tick both boxes", str(e.exception))
        self.assertEqual(self.passes.data, {})

    def test_an_account_without_a_channel_and_missing_keys(self):
        self.google.channel = None
        with self.assertRaises(connections.ConnectError) as e:
            self.connect()
        self.assertIn("has no YouTube channel", str(e.exception))
        with self.assertRaises(connections.ConnectError) as e:
            connections.connect(self.s, self.conn, None, ask=asker(), environ={})
        self.assertIn("GOOGLE_OAUTH_CLIENT_ID", str(e.exception))

    def test_disconnecting_cancels_the_pass_at_google_too(self):
        self.connect()
        self.assertEqual(connections.remove(self.s, self.conn, None, "riyacooks"), "Riya Cooks")
        self.assertEqual((self.passes.data, self.google.revoked), ({}, [REFRESH]))
        self.assertFalse(connections.status(self.s, self.conn, None)[0]["connected"])
        self.assertIsNone(connections.remove(self.s, self.conn, None, "nobody"))

    def test_the_locked_file_for_a_server(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(folder))
        store = connections.FileStore(folder / "connections.json")
        store.put(OWN, "Riya Cooks", REFRESH)
        self.assertEqual(stat.S_IMODE(os.stat(folder / "connections.json").st_mode), 0o600, "only its owner can read it")
        self.assertEqual(store.get(OWN), REFRESH)
        store.remove(OWN)
        self.assertIsNone(store.get(OWN))

    def test_a_fresh_empty_window_for_each_sign_in(self):
        from unittest import mock
        with mock.patch.object(connections.shutil, "which", lambda name: "/usr/bin/" + name), \
                mock.patch.object(connections.subprocess, "Popen") as popen, \
                mock.patch.object(connections.tempfile, "mkdtemp", side_effect=["/tmp/p1", "/tmp/p2"]):
            opener = connections.fresh_window_opener()
            opener("https://accounts.google.com/x")
            opener("https://accounts.google.com/y")
        first, second = popen.call_args_list[0][0][0], popen.call_args_list[1][0][0]
        self.assertEqual(first[:2], ["/usr/bin/google-chrome", "--user-data-dir=/tmp/p1"])
        self.assertEqual(first[-1], "https://accounts.google.com/x")
        self.assertEqual(second[1], "--user-data-dir=/tmp/p2", "every sign-in gets its own empty profile")
        with mock.patch.object(connections.shutil, "which", lambda name: None):
            self.assertIsNone(connections.fresh_window_opener(), "no Chrome: the usual browser is used")

    def test_the_real_listener_takes_the_answer_once_and_only_on_this_computer(self):
        import threading
        import urllib.request

        def browser(url):       # the "browser" comes straight back with Google's answer
            redirect = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["r"]
            threading.Thread(target=lambda: urllib.request.urlopen(redirect + "/?code=abc&state=xyz").read()).start()
        got = connections.browser_ask(lambda redirect: "https://example.test/?r=" + redirect, say=lambda line: None,
                                      timeout=5, open_browser=browser)
        self.assertEqual(got, {"code": "abc", "state": "xyz"})
        with self.assertRaises(connections.ConnectError):
            connections.browser_ask(lambda redirect: "https://example.test/", say=lambda line: None, timeout=0.01,
                                    open_browser=lambda url: None)


class ReadingNumbers(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings()
        self.google = FakeGoogle(self.net)
        connections.connect(self.s, self.conn, None, ask=asker(), say=lambda line: None, now=NOW, environ=ENV)
        os.environ.update(ENV)
        self.addCleanup(lambda: [os.environ.pop(k) for k in ENV])
        self.today = dt.datetime.fromtimestamp(NOW, self.s.tz).date()

    def collect(self, now=NOW):
        return analytics.collect(self.s, self.conn, None, now)

    def test_the_first_read_goes_back_400_days_and_later_reads_repeat_ten(self):
        got = self.collect()
        self.assertEqual((got["channels"], got["days"], got["problems"]), (1, 401, []))
        n = lambda table: self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]     # noqa: E731
        self.assertEqual((n("own_daily"), n("own_subs"), n("own_traffic"), n("own_video_stats")),
                         (401 * 3, 401, 401 * 2, 4))
        first = len(self.google.reports)
        self.collect(NOW + 86400)
        asked = self.google.reports[first:]
        self.assertEqual(asked[0]["startDate"], (self.today - dt.timedelta(days=10)).isoformat())
        self.assertEqual(len(asked), 3 + 2, "three daily reports for the short span, two per-video reports")
        self.assertEqual(n("own_daily"), 402 * 3, "one new day; the repeated days are replaced, not doubled")
        self.assertEqual({r["content"] for r in self.conn.execute("SELECT DISTINCT content FROM own_daily")},
                         {"long", "live", "shorts"})

    def test_numbers_against_the_bars(self):
        self.collect()
        row = analytics.numbers(self.s, self.conn, None, NOW)[0]
        self.assertEqual(row["hours_365"], {"long": 365.0, "live": 365.0, "shorts": 365.0}, "60 minutes a day each")
        self.assertEqual(row["hours_that_count"], 730.0, "long videos and live streams count; Shorts don't")
        self.assertEqual((row["shorts_views_90"], row["shorts_engaged_90"]), (9000, 7200))
        self.assertEqual((row["views_28"], row["gained_28"], row["lost_28"]), (8400, 84, 28))
        text = analytics.text([row])
        for part in ("Watch hours, last 365 days: 730.0 from long videos (365.0) and live streams (365.0)",
                     "Bar for ad money (apply by 31 Jan 2027): 1,000 subscribers (reached) and 4,000 hours (you: "
                     "18.2%) or 10,000,000 Shorts views (you: 0.07%)",
                     "Bar for ad money from 1 Feb 2027: 1,000 subscribers (reached) and 8,000 hours (you: 9.1%)",
                     "it counts \"qualified watch hours\"",
                     "Shorts views, last 90 days: 7,200 engaged views, the kind the bar counts (all views: 9,000)",
                     "Where viewers came from: shorts 2,800, yt_search 2,800.",
                     "people watch 46% of it", "The Earn page in YouTube Studio is the judge"):
            self.assertIn(part, text)
        self.assertNoSecret(text)

    def test_impressions_come_from_the_daily_file_once_google_makes_it(self):
        self.collect()
        self.assertEqual(self.google.jobs[0]["reportTypeId"], "channel_reach_basic_a1")
        self.assertIn("the daily file was switched on", db.get_meta(self.conn, f"analytics_notes:{OWN}")[-1])
        self.assertIn("no file from Google yet", analytics.text(analytics.numbers(self.s, self.conn, None, NOW)))
        day = (self.today - dt.timedelta(days=3)).strftime("%Y%m%d")
        self.google.files["https://files.example/r1"] = (
            "date,channel_id,video_id,traffic_source_type,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
            f"{day},x,own-vid-1,1,1000,0.05\n{day},x,own-vid-1,3,3000,0.01\n{day},x,own-vid-2,1,500,0.1\nbroken,row\n")
        self.collect(NOW + 86400)
        rows = [tuple(r) for r in self.conn.execute("SELECT video_id, impressions, clicks FROM own_reach ORDER BY video_id")]
        self.assertEqual(rows, [("own-vid-1", 4000, 80.0), ("own-vid-2", 500, 50.0)])
        row = analytics.numbers(self.s, self.conn, None, NOW + 86400)[0]
        self.assertEqual((row["impressions_28"], row["click_rate_28"]), (4500, 2.9))
        self.collect(NOW + 2 * 86400)
        self.assertEqual(len(self.google.jobs), 1, "the job is made once, and a file is read once")
        self.assertEqual(len(self.net.urls("files.example/r1")), 1)

    def test_a_click_rate_in_percent_is_read_as_percent_and_noticed(self):
        day = (self.today - dt.timedelta(days=3)).strftime("%Y%m%d")
        head = "date,channel_id,video_id,traffic_source_type,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
        analytics.save_reach(self.conn, OWN, head + f"{day},x,v1,1,1000,0.05\n")
        self.assertEqual(db.get_meta(self.conn, "notices", {}), {}, "a share: nothing to say")
        analytics.save_reach(self.conn, OWN, head + f"{day},x,v2,1,1000,4.5\n{day},x,v3,1,1000,0.8\n")
        rows = dict(self.conn.execute("SELECT video_id, clicks FROM own_reach").fetchall())
        self.assertEqual(rows, {"v1": 50.0, "v2": 45.0, "v3": 8.0}, "the whole file is percents, 0.8 too")
        self.assertIn("as a percent (up to 4.5)", db.get_meta(self.conn, "notices")["reach_ctr_percent"]["text"])
        analytics.save_reach(self.conn, OWN, head + f"{day},x,v4,1,1000,0.6\n")
        self.assertEqual(self.conn.execute("SELECT clicks FROM own_reach WHERE video_id = 'v4'").fetchone()[0], 6.0,
                         "every file after it is percents too")

    def test_an_older_report_shape_and_an_ended_sign_in(self):
        self.google.refuse_engaged = True
        got = self.collect()
        self.assertEqual(got["problems"], [])
        self.assertIn("engaged views were not given", db.get_meta(self.conn, f"analytics_notes:{OWN}"))
        self.google.ended = True
        got = self.collect(NOW + 86400)
        self.assertEqual(got["channels"], 0)
        self.assertIn("Riya Cooks: Google ended this sign-in", got["problems"][0])
        self.assertIn("Connect again: python -m vidur connect youtube", got["problems"][0])

    def test_it_runs_inside_the_collect_and_never_shows_a_pass(self):
        results = collect.run(self.s, self.conn, None, ["analytics"], NOW)
        self.assertEqual(results[0]["note"], "1 channels, 401 days")
        log = "\n".join(self.conn.iterdump())
        for secret in SECRETS:
            self.assertNotIn(secret, log)

    def test_the_commands(self):
        home = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(home))
        with open(os.path.join(home, "vidur.yaml"), "w") as f:
            f.write(f"content:\n  channels:\n    - {{name: Riya Cooks, youtube: {OWN}, niche: cooking}}\n")
        conn = db.connect(os.path.join(home, "vidur.db"))
        seed_niche(conn)
        conn.close()

        def run(*argv):
            out = io.StringIO()
            code = cli.main(["--home", home, *argv], out)
            for secret in SECRETS:
                self.assertNotIn(secret, out.getvalue())
            return code, out.getvalue()
        self.passes.data.clear()
        self.assertIn("· Riya Cooks: not connected", run("connect", "status")[1])
        self.assertIn("Not connected. Run: python -m vidur connect youtube", run("numbers")[1])
        self.passes.data[OWN] = REFRESH
        self.assertIn("Connected, nothing read yet", run("numbers")[1])
        code, text = run("collect", "--only", "analytics")
        self.assertEqual((code, text.strip()), (0, "✓ analytics: 1 channels, 401 days"))
        self.assertIn("Watch hours, last 365 days: 730.0", run("numbers")[1])
        code, text = run("connect", "remove", "riyacooks")
        self.assertIn("Disconnected: Riya Cooks", text)
        self.assertEqual(run("connect", "remove", "riyacooks")[0], 0)
        self.assertEqual(run("connect", "remove", "nobody")[0], 2)

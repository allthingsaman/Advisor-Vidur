"""The daily health card (Vidur 1.7.0): silent when all is well, one line per problem."""
import datetime as dt
import json
import tempfile
from pathlib import Path

from vidur import ai, db, health, keys

from .helpers import DAY, NOW, Base, niche_settings
from .test_apply import ENV, FakeSMTP

HERMES_OK = {("cron", "doctor"): "✓ Cron doctor found no issues\n  Checked 2 active job(s).",
             ("cron", "incidents"): "No cron failure incidents recorded.",
             ("--version",): "Hermes Agent v0.23.6 (2026.12.2) · stable"}


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


class Health(Base):
    def setUp(self):
        super().setUp()
        FakeSMTP.sent, FakeSMTP.refuse = [], False
        self.s = niche_settings()
        root = Path(tempfile.mkdtemp())
        self.home = root / "vidur"
        self.home.mkdir()
        (root / "cron").mkdir()
        self.jobs = root / "cron" / "jobs.json"
        self.write_jobs([{"name": "vidur-brief", "enabled": True, "schedule": {"kind": "cron"}, "last_status": "ok",
                          "next_run_at": iso(NOW + 3600)},
                         {"name": "old reminder", "enabled": False, "schedule": {"kind": "once"}, "last_status": "error"}])
        self.hermes = dict(HERMES_OK)
        self.net.on("api.github.com/repos/NousResearch/hermes-agent/releases/latest", body={"tag_name": "v0.23.6"})

    def write_jobs(self, jobs):
        self.jobs.write_text(json.dumps({"jobs": jobs}))

    def run_hermes(self, args):
        return self.hermes.get(tuple(args))

    def daily(self, now=NOW, env=None):
        return health.run_daily(self.s, self.conn, self.home, now, run=self.run_hermes,
                                environ={} if env is None else env, smtp=FakeSMTP)

    def test_all_well_is_silent_and_the_review_gets_the_full_picture(self):
        self.assertEqual(self.daily(), "")
        lines = health.review_lines(self.conn, NOW + 3 * 3600)
        self.assertIn("• Timed jobs: all 1 ran fine.", lines, "a one-time job that ended doesn't count")
        self.assertIn("• Hermes 0.23.6: the newest stable.", lines)
        self.assertTrue(any(x.startswith("• Disk: ") for x in lines))

    def test_a_failed_job_a_lost_message_and_a_late_one(self):
        self.write_jobs([
            {"name": "vidur-scout", "enabled": True, "schedule": {"kind": "cron"}, "last_status": "error",
             "failure_streak": 3, "last_error": "Traceback ... KeyError: 'x'", "next_run_at": iso(NOW + 60)},
            {"name": "vidur-daily", "enabled": True, "schedule": {"kind": "cron"}, "last_status": "ok",
             "last_delivery_error": "telegram: chat not found", "next_run_at": iso(NOW + 60)},
            {"name": "vidur-week", "enabled": True, "schedule": {"kind": "cron"}, "last_status": "ok",
             "next_run_at": iso(NOW - 5 * 3600)}])
        self.hermes[("cron", "incidents")] = "1 open incident: vidur-scout failing since 05:15"
        card = self.daily()
        self.assertTrue(card.startswith("Vidur · health · Sun 10 Jan\n\n• "), card)
        self.assertIn("• vidur-scout failed its last run (3 in a row): Traceback ... KeyError: 'x'", card)
        self.assertIn("• vidur-daily ran, but its message was not delivered: telegram: chat not found", card)
        self.assertIn("• vidur-week is overdue since Sun 01:30 (is Hermes' scheduler on?)", card)
        self.assertIn("• hermes cron incidents: 1 open incident", card)
        self.assertNotIn("all 3 ran fine", card)

    def test_ai_youtube_and_meta_limits(self):
        yday = NOW - DAY
        for k in range(1, 3):
            self.conn.execute("INSERT INTO usage (day, service, key_name, calls, errors) VALUES (?, 'groq', ?, 40, 1)",
                              (keys.day_of("groq", yday), f"GROQ_API_KEY_{k}"))
        for k in range(1, 3):                   # 17 Dec 2026: a Gemini key runs out per model, not as a whole
            self.conn.execute("INSERT INTO usage (day, service, key_name, calls, errors) VALUES (?, 'gemini', ?, 30, 1)",
                              (keys.day_of("gemini", yday), f"GEMINI_API_KEY_{k}"))
        self.conn.execute("INSERT INTO usage (day, service, key_name, calls, errors) VALUES (?, 'nvidia', 'N', 3, 0)",
                          (keys.day_of("nvidia", yday),))
        self.conn.execute("INSERT INTO usage (day, service, key_name, calls, units) VALUES (?, 'youtube', 'Y', 9500, 9500)",
                          (keys.day_of("youtube", yday),))
        day = dt.datetime.fromtimestamp(yday, self.s.tz).date().isoformat()
        self.conn.execute("INSERT INTO usage (day, service, key_name, calls, errors, last_error) VALUES "
                          "(?, 'instagram', '15h', 190, 2, 'HTTP 400')", (day,))
        card = self.daily()
        self.assertIn("• Groq yesterday: 80 calls on 2 keys, 2 hit their limit: every key had to rest, so some AI "
                      "writing may have failed.", card)
        self.assertIn("• Gemini yesterday: 60 calls on 2 keys, 2 hit a model's limit: every key ran out on at least "
                      "one model (each model has its own free calls), so some AI writing may have failed.", card)
        self.assertNotIn("NVIDIA", card, "3 calls, no limit: fine")
        self.assertIn("• YouTube yesterday: 9,500 of 10,000 points, 0 of 90 searches. Near the cap", card)
        self.assertIn("• Meta yesterday: 190 calls, busiest hour 15h with 190; 2 refused (last: HTTP 400).", card)
        self.assertIn("• NVIDIA yesterday: 3 calls on 1 key.", health.review_lines(self.conn, NOW))

    def test_nobody_looking_at_pictures_is_told_the_same_day_and_once(self):
        """18 to 23 Dec 2026: 28 news cards went out with no look at their photo, and nothing said so."""
        self.assertEqual(health.eyes(self.s, self.conn, NOW), [], "nothing looked at yet: nothing to say")
        db.set_meta(self.conn, ai.LOOKS, {"ok_at": NOW - 9000, "since": NOW - 1800, "fails": 9, "why": "HTTP 503"})
        self.assertEqual(health.eyes_alarm(self.s, self.conn, NOW), "", "half an hour may be a busy spell")
        said = health.eyes_alarm(self.s, self.conn, NOW + 1800)
        self.assertIn("No AI has been able to look at a picture since", said)
        self.assertIn("HTTP 503", said)
        self.assertEqual(health.eyes_alarm(self.s, self.conn, NOW + 3600), "", "once per outage")
        self.assertIn("on code's checks alone", self.daily(NOW + 7200), "and every morning until it works again")
        db.set_meta(self.conn, ai.LOOKS, {"ok_at": NOW + 8000})
        self.assertEqual(health.eyes(self.s, self.conn, NOW + 9000)[0]["ok"], True)
        db.set_meta(self.conn, ai.LOOKS, {"ok_at": NOW, "since": NOW, "fails": 2, "why": "x"})
        self.assertTrue(health.eyes(self.s, self.conn, NOW + 90000)[0]["ok"], "two misses in a quiet day are no outage")

    def test_sign_ins(self):
        db.set_meta(self.conn, "linkedin_account", {"sub": "x", "name": "Riya", "since": NOW - 50 * DAY,
                                                    "expires_at": NOW + 9 * DAY})
        db.set_meta(self.conn, "connection:youtube:UC1", {"since": NOW - 3 * DAY, "name": "Riya Cooks"})
        FakeSMTP.refuse = True
        card = self.daily(env=ENV)
        self.assertIn("• LinkedIn pass: runs out in 9 days. Sign in again: scripts/connect-linkedin.sh.", card)
        self.assertIn("• Gmail refused the app password (a changed Google password ends app passwords)", card)
        self.assertNotIn("SECRET", card)
        self.assertIn("• YouTube sign-in: 3 days old. If it still works after 7 days, Google's app is not in Testing.",
                      health.review_lines(self.conn, NOW))
        self.conn.execute("INSERT INTO runs (part, started_at, ok, note) VALUES ('analytics', ?, 1, "
                          "'1 problem(s): Riya Cooks: Google ended this sign-in (it was removed)')", (NOW - 3600,))
        self.assertIn("Google ends sign-ins every 7 days: set it to In production", self.daily(env={}))
        FakeSMTP.refuse = False
        self.conn.execute("DELETE FROM runs")
        self.assertNotIn("Gmail", self.daily(NOW + 6 * DAY, env=ENV))
        self.assertIn("• Gmail: the app password logs in.", health.review_lines(self.conn, NOW + 6 * DAY))
        self.assertIn("working 9 days on, so Google's app is not in Testing", "\n".join(
            health.review_lines(self.conn, NOW + 6 * DAY)))

    def test_a_scout_with_nothing_new_three_days_running(self):
        db.set_meta(self.conn, "watch_counts:jobs", [["2027-01-07", 4], ["2027-01-08", 0], ["2027-01-08", 0],
                                                     ["2027-01-09", 0], ["2027-01-10", 0]])
        db.set_meta(self.conn, "watch_counts:news", [["2027-01-08", 0], ["2027-01-09", 3], ["2027-01-10", 0]])
        card = self.daily()
        self.assertIn("• The jobs scout found nothing new 3 days running: a source may be broken.", card)
        self.assertNotIn("tech news", card)

    def test_a_newer_hermes_is_told_once_and_linkedins_version_before_it_retires(self):
        self.hermes[("--version",)] = "Hermes Agent v0.23.5 (2026.9.24) · stable"
        self.assertIn("• Hermes 0.23.5 on the server; the newest stable is 0.23.6.", self.daily())
        self.assertEqual(self.daily(), "", "told once a version")
        self.assertIn("Hermes 0.23.5 on the server", "\n".join(health.review_lines(self.conn, NOW)))
        self.s.data["linkedin"]["api_version"] = "202602"
        self.assertIn("• LinkedIn API version 202602: LinkedIn retires it around 15 Feb 2027 (36 days): set "
                      "linkedin.api_version to a newer one.", self.daily())

    def test_notices_and_the_click_rate_are_shown_once(self):
        db.add_notice(self.conn, "reach_ctr_percent", "Google's reach file gives the click rate as a percent.")
        self.assertIn("• Google's reach file gives the click rate as a percent.", self.daily())
        self.assertEqual(self.daily(NOW + 60), "")

    def test_no_hermes_here_is_fine(self):
        got = health.run_daily(self.s, self.conn, self.home, NOW, run=lambda args: None, environ={}, smtp=FakeSMTP)
        self.assertEqual(got, "")
        self.jobs.unlink()
        lines = health.check_all(self.s, self.conn, self.home, NOW, run=lambda args: None, environ={}, smtp=FakeSMTP)
        self.assertIn("Timed jobs: Hermes' jobs file is not on this computer.", [c["line"] for c in lines])

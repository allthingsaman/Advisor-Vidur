import sqlite3
import tempfile
import unittest
from pathlib import Path

from vidur import db, net

from .helpers import DAY, NOW, OWN

HOUR = 3600


def video(vid="v1", views=100, age_days=1.0, **more):
    return {"id": vid, "channel_id": OWN, "kind": "long", "title": "A video", "published_at": int(NOW - age_days * DAY),
            "views": views, **more}


def readings(conn, vid="v1"):
    return [r["views"] for r in conn.execute("SELECT views FROM video_views WHERE video_id = ? ORDER BY at", (vid,))]


class TheFile(unittest.TestCase):
    def test_a_new_file_gets_every_table_and_survives_reopening(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "vidur.db"
            conn = db.connect(path)
            self.assertEqual(set(db.counts(conn)), {"channels", "videos", "video_views", "items", "runs"})
            db.save_video(conn, video(), NOW)
            conn.commit()
            conn.close()
            again = db.connect(path)
            self.assertEqual(db.counts(again)["videos"], 1)
            self.assertEqual(again.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRATIONS))
            again.close()

    def test_a_database_from_a_newer_vidur_is_refused(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("PRAGMA user_version = 99")
        with self.assertRaises(RuntimeError):
            db.migrate(conn)


class Videos(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)

    def test_new_then_updated(self):
        self.assertTrue(db.save_video(self.conn, video(views=100, duration_s=200, likes=9), NOW))
        self.assertFalse(db.save_video(self.conn, video(views=150, title="A new title"), NOW + HOUR))
        row = self.conn.execute("SELECT * FROM videos").fetchone()
        self.assertEqual((row["views"], row["title"], row["first_seen"], row["updated_at"]),
                         (150, "A new title", NOW, NOW + HOUR))
        self.assertEqual((row["duration_s"], row["likes"]), (200, 9), "a reading without a number keeps the old one")

    def test_views_of_a_young_video_are_kept_about_hourly(self):
        db.save_video(self.conn, video(views=100), NOW)
        db.save_video(self.conn, video(views=100), NOW + HOUR)            # no change: nothing to keep
        db.save_video(self.conn, video(views=120), NOW + HOUR + 600)      # changed, an hour on: kept
        db.save_video(self.conn, video(views=130), NOW + HOUR + 1200)     # ten minutes later: too soon
        db.save_video(self.conn, video(views=180), NOW + 2 * HOUR + 600)
        self.assertEqual(readings(self.conn), [100, 120, 180])

    def test_views_of_an_old_video_are_kept_daily(self):
        old = dict(age_days=400)
        db.save_video(self.conn, video(views=5000, **old), NOW)
        db.save_video(self.conn, video(views=5010, **old), NOW + 5 * HOUR)
        db.save_video(self.conn, video(views=5030, **old), NOW + 24 * HOUR)
        self.assertEqual(readings(self.conn), [5000, 5030])

    def test_hidden_views_make_no_reading(self):
        db.save_video(self.conn, video(views=None), NOW)
        self.assertEqual(readings(self.conn), [])

    def test_channel_numbers_and_history(self):
        base = {"id": OWN, "slug": "riyacooks", "name": "Riya Cooks", "role": "own", "niche": "cooking"}
        db.save_channel(self.conn, {**base, "handle": "@riya", "subscribers": 100, "total_views": 9, "video_count": 2},
                        NOW, "2027-01-09")
        db.save_channel(self.conn, {**base, "subscribers": 104}, NOW + DAY, "2027-01-10")
        db.save_channel(self.conn, {**base, "name": "Riya Cooks!"}, NOW + DAY)       # a read without numbers
        row = self.conn.execute("SELECT * FROM channels").fetchone()
        self.assertEqual((row["name"], row["subscribers"], row["handle"], row["total_views"]),
                         ("Riya Cooks!", 104, "@riya", 9))
        history = self.conn.execute("SELECT day, subscribers FROM channel_stats ORDER BY day").fetchall()
        self.assertEqual([tuple(r) for r in history], [("2027-01-09", 100), ("2027-01-10", 104)])


class Items(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)

    def test_a_headline_is_saved_once_per_topic(self):
        h = {"key": "k1", "title": "Headline", "url": "u", "publisher": "P", "published_at": NOW}
        self.assertEqual(db.save_items(self.conn, "news", "cooking", [h, {**h, "key": "k2"}], NOW), 2)
        self.assertEqual(db.save_items(self.conn, "news", "cooking", [h], NOW + 60), 0)
        self.assertEqual(db.save_items(self.conn, "news", "anime", [h], NOW + 60), 1)
        self.assertEqual(db.counts(self.conn)["items"], 3)

    def test_a_calendar_entry_can_move(self):
        e = {"key": "show:3", "title": "Show · episode 3", "happens_at": NOW + DAY, "extra": {"popularity": 5}}
        db.save_items(self.conn, "calendar", "anime", [e], NOW)
        self.assertEqual(db.save_items(self.conn, "calendar", "anime", [{**e, "happens_at": NOW + 2 * DAY}], NOW), 0)
        row = self.conn.execute("SELECT happens_at, extra FROM items").fetchone()
        self.assertEqual((row["happens_at"], row["extra"]), (NOW + 2 * DAY, '{"popularity": 5}'))

    def test_old_news_is_dropped_and_the_rest_stays(self):
        db.save_items(self.conn, "news", "t", [{"key": "old", "title": "Old", "published_at": NOW - 40 * DAY},
                                               {"key": "new", "title": "New", "published_at": NOW - DAY}], NOW)
        db.save_items(self.conn, "calendar", "anime", [{"key": "past", "title": "Past", "happens_at": NOW - 40 * DAY},
                                                       {"key": "soon", "title": "Soon", "happens_at": NOW + DAY}], NOW)
        db.log_run(self.conn, "news", NOW - 40 * DAY, 1.0, True, "old run")
        db.log_run(self.conn, "news", NOW, 1.0, True, "x" * 900)
        self.assertEqual(db.prune(self.conn, NOW, 30), 3)
        self.assertEqual({r["key"] for r in self.conn.execute("SELECT key FROM items")}, {"new", "soon"})
        self.assertEqual(len(db.last_runs(self.conn)[0]["note"]), 500, "a long note is cut, not stored whole")

    def test_last_runs_gives_the_newest_of_each_part(self):
        db.log_run(self.conn, "news", NOW - 100, 1, True, "first")
        db.log_run(self.conn, "news", NOW, 1, False, "second")
        db.log_run(self.conn, "youtube", NOW, 2, True, "yt")
        self.assertEqual([(r["part"], r["note"], r["ok"]) for r in db.last_runs(self.conn)],
                         [("news", "second", 0), ("youtube", "yt", 1)])


if __name__ == "__main__":
    unittest.main()


class NeverHoldsTheDatabase(unittest.TestCase):
    """8 Dec 2026: "YouTube replies: this run failed (database is locked)". A job that kept a write open while it
    waited for the internet made every other job wait past the busy timeout. Since then every web call (net.request)
    and every long helper program first commits this thread's open writes (db.release)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "vidur.db"
        self.a = db.connect(self.path)
        self.b = db.connect(self.path)
        self.b.execute("PRAGMA busy_timeout = 300")      # the other job gives up fast in this test

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.dir.cleanup()

    def test_another_job_can_write_while_one_waits_for_the_internet(self):
        wrote = []

        def transport(method, url, headers, body, timeout):   # the "internet": the other job writes meanwhile
            self.b.execute("INSERT INTO meta (key, value) VALUES ('other', '1')")
            self.b.commit()
            wrote.append(True)
            return net.Response(200, b"{}")
        old = net.set_transport(transport)
        try:
            db.set_meta(self.a, "mine", 1)                  # a write left open, as the radar did
            self.assertTrue(self.a.in_transaction)
            net.get("https://example.com")
        finally:
            net.set_transport(old)
        self.assertEqual(wrote, [True], "the other job's write did not wait")
        self.assertFalse(self.a.in_transaction)
        self.assertEqual(db.get_meta(self.b, "mine"), 1, "the first job's write was kept, not lost")

    def test_release_touches_only_this_threads_connections(self):
        import threading
        db.set_meta(self.a, "mine", 1)
        got = []
        t = threading.Thread(target=lambda: got.append(db.release()))
        t.start()
        t.join()
        self.assertEqual(got, [0])
        self.assertTrue(self.a.in_transaction, "another thread never commits this one's write")
        self.assertEqual(db.release(), 1)

    def test_a_lock_is_told_only_when_three_runs_in_a_row_hit_it(self):
        self.assertFalse(db.locked_again(self.a, "ytreplies", 100))
        self.assertFalse(db.locked_again(self.a, "ytreplies", 200))
        self.assertTrue(db.locked_again(self.a, "ytreplies", 300))
        db.lock_cleared(self.a, "ytreplies")
        self.assertFalse(db.locked_again(self.a, "ytreplies", 400), "a good run starts the count again")
        self.assertTrue(db.is_locked(sqlite3.OperationalError("database is locked")))
        self.assertFalse(db.is_locked(sqlite3.OperationalError("no such table: x")))

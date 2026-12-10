import calendar
import tempfile
import unittest
from pathlib import Path

from vidur import db, keys
from vidur.keys import Key, KeyPool, NoKey
from vidur.settings import Settings

from .helpers import ALL_SECRETS, ENV, GEMINI_SECRET, GROQ_SECRETS, NOW, YOUTUBE_SECRET, pool


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


class FindingKeys(unittest.TestCase):
    def test_the_key_file_format(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "keys.env"
            f.write_text("# a comment\n\nA=1\nexport B = 'two'\nC=\"three=3\"\nEMPTY=\nnot a line\n", encoding="utf-8")
            self.assertEqual(keys.read_env_file(f), {"A": "1", "B": "two", "C": "three=3"})
        self.assertEqual(keys.read_env_file("/nonexistent/keys.env"), {})

    def test_keys_are_recognised_by_name_or_by_shape(self):
        found = keys.find_keys({
            **ENV, "GEMINI_API_KEY_2": "AIzaFAKEsecondgemini0001", "API_KEY_8": "cfFAKEcloudflaretoken001",
            "NVIDIA_API_KEY": "nvapi-FAKEnotours000001", "TELEGRAM_BOT_TOKEN": "123:FAKEtelegram00001", "API_KEY_10": ""})
        self.assertEqual([(k.service, k.name) for k in found], [
            ("groq", "API_KEY_1"), ("groq", "API_KEY_2"), ("gemini", "API_KEY_9"), ("gemini", "GEMINI_API_KEY_2"),
            ("groq", "GROQ_API_KEY"), ("nvidia", "NVIDIA_API_KEY"), ("youtube", "YOUTUBE_API_KEY")],
            "an NVIDIA key is used for the brief's advice; Cloudflare and the bot token are never pool keys")

    def test_the_same_key_under_two_names_counts_once(self):
        found = keys.find_keys({"API_KEY_1": GROQ_SECRETS[0], "GROQ_API_KEY": GROQ_SECRETS[0]})
        self.assertEqual(len(found), 1)

    def test_file_then_environment_on_top(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "keys.env"
            f.write_text(f"GROQ_API_KEY={GROQ_SECRETS[0]}\nYOUTUBE_API_KEY={YOUTUBE_SECRET}\n", encoding="utf-8")
            p = KeyPool.from_env(Settings({"keys": {"file": str(f)}}), environ={"GROQ_API_KEY": GROQ_SECRETS[1]})
            self.assertEqual(p.services(), {"groq": 1, "youtube": 1})
            self.assertEqual(p.pick("groq").reveal(), GROQ_SECRETS[1])
            other = Path(d) / "other.env"
            other.write_text(f"GEMINI_API_KEY={GEMINI_SECRET}\n", encoding="utf-8")
            p = KeyPool.from_env(Settings({"keys": {"file": str(f)}}), environ={"VIDUR_KEYS_FILE": str(other)})
            self.assertEqual(p.services(), {"gemini": 1, "groq": 1, "youtube": 1}, "both files are read")


class NeverPrinted(unittest.TestCase):
    def test_a_key_shows_only_its_name(self):
        k = Key("API_KEY_1", "groq", GROQ_SECRETS[0])
        for shown in (repr(k), str(k), f"{k}", "%s" % k, repr([k]), repr({"key": k})):
            self.assertNotIn(GROQ_SECRETS[0], shown)
            self.assertIn("API_KEY_1", shown)
        self.assertEqual(k.reveal(), GROQ_SECRETS[0])
        self.assertFalse(hasattr(k, "__dict__"), "nothing can dump the key's fields by accident")

    def test_scrub_removes_every_known_key(self):
        pool()
        text = "failed: " + " and ".join(ALL_SECRETS) + f" Bearer {GROQ_SECRETS[0]}xyz"
        clean = keys.scrub(text)
        for s in ALL_SECRETS:
            self.assertNotIn(s, clean)
        self.assertEqual(clean.count("***"), len(ALL_SECRETS) + 1)

    def test_no_key_reaches_the_database_or_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "vidur.db"
            conn = db.connect(path)
            p = pool(conn)
            for k in p.keys:
                p.used(k, tokens=5)
                p.block(k, 60, f"the service said: bad key {k.reveal()}")
            with self.assertRaises(NoKey) as e:
                p.pick("groq")
            conn.commit()
            conn.close()
            stored = b"".join(f.read_bytes() for f in Path(d).iterdir())
            for s in ALL_SECRETS:
                self.assertNotIn(s, str(e.exception))
                self.assertNotIn(s.encode(), stored)


class TakingTurns(unittest.TestCase):
    def test_the_main_key_takes_every_call(self):
        p = pool()
        order = []
        for _ in range(6):
            k = p.pick("groq")
            p.used(k)
            order.append(k.name)
        self.assertEqual(order, ["GROQ_API_KEY"] * 6)      # no number: the main key (his rule, 9 Dec 2026)

    def test_the_next_key_answers_only_while_the_ones_before_it_rest(self):
        now = [1_800_000_000.0]
        p = pool(clock=lambda: now[0])
        main = p.pick("groq")
        p.block(main, 60, "this key hit its limit")
        self.assertEqual(p.pick("groq").name, "API_KEY_1")
        p.block(p.pick("groq"), 60, "this key hit its limit")
        self.assertEqual(p.pick("groq").name, "API_KEY_2")
        now[0] += 61                                          # the main key's rest is over: it takes the calls again
        self.assertEqual(p.pick("groq").name, "GROQ_API_KEY")

    def test_no_key_of_that_service(self):
        with self.assertRaises(NoKey) as e:
            pool(env={"YOUTUBE_API_KEY": YOUTUBE_SECRET}).pick("groq")
        self.assertIn("no groq key is set", str(e.exception))

    def test_a_key_at_its_daily_cap_is_skipped(self):
        p = pool(limits={"groq": {"calls_per_day": 2}, "youtube": {"units_per_day": 3}})
        for _ in range(6):
            p.used(p.pick("groq"))
        with self.assertRaises(NoKey) as e:
            p.pick("groq")
        self.assertIn("today's 2 calls are used", str(e.exception))
        yt = p.pick("youtube")
        p.used(yt, units=3)
        with self.assertRaises(NoKey) as e:
            p.pick("youtube")
        self.assertIn("today's 3 points are used", str(e.exception))

    def test_a_resting_key_comes_back(self):
        clock = Clock()
        p = pool(clock=clock)
        first = p.pick("groq")
        p.block(first, 120, "this key hit its limit")
        self.assertNotEqual(p.pick("groq").name, first.name)
        clock.t += 121
        for k in p.keys:
            if k.service == "groq" and k is not first:
                p.used(k)
        self.assertEqual(p.pick("groq").name, first.name)

    def test_use_is_remembered_between_runs(self):
        conn = db.connect(":memory:")
        self.addCleanup(conn.close)
        p = pool(conn)
        k = p.pick("groq")
        p.used(k, tokens=700)
        p.used(k, calls=1, tokens=300)
        again = pool(conn)
        self.assertEqual(again.pick("groq").name, k.name)     # the main key again: use is no reason to switch
        groq = next(u for u in again.usage_today() if u["service"] == "groq")
        self.assertEqual((groq["calls"], groq["tokens"], groq["keys"]), (2, 1000, 3))

    def test_a_new_day_starts_from_zero_on_the_services_own_clock(self):
        late = calendar.timegm((2027, 1, 10, 7, 30, 0))      # 11:30 pm on 9 Jan in California
        self.assertEqual(keys.day_of("youtube", late), "2027-01-09")
        self.assertEqual(keys.day_of("groq", late), "2027-01-10")
        self.assertEqual(keys.seconds_to_reset("youtube", late), 1800)
        clock = Clock(late)
        conn = db.connect(":memory:")
        self.addCleanup(conn.close)
        p = pool(conn, limits={"youtube": {"units_per_day": 5}}, clock=clock)
        p.used(p.pick("youtube"), units=5)
        with self.assertRaises(NoKey):
            p.pick("youtube")
        clock.t += 3600
        self.assertEqual(p.pick("youtube").service, "youtube")

    def test_block_for_today_lasts_until_the_reset(self):
        clock = Clock(calendar.timegm((2027, 1, 10, 7, 30, 0)))
        p = pool(clock=clock)
        p.block_for_today(p.pick("youtube"), "today's free YouTube points are used")
        clock.t += 1700
        with self.assertRaises(NoKey) as e:
            p.pick("youtube")
        self.assertIn("free YouTube points are used", str(e.exception))
        clock.t += 200
        p.pick("youtube")

    def test_usage_report(self):
        p = pool(limits={"groq": {"calls_per_day": 1000}, "youtube": {"units_per_day": 3000}})
        k = p.pick("groq")
        p.used(k, tokens=50)
        p.block(k, 60, "resting")
        report = {u["service"]: u for u in p.usage_today()}
        self.assertEqual((report["groq"]["calls_cap"], report["groq"]["resting"], report["groq"]["errors"]), (3000, 1, 1))
        self.assertEqual((report["youtube"]["units_cap"], report["gemini"]["calls_cap"]), (3000, None))


if __name__ == "__main__":
    unittest.main()

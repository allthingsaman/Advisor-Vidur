import datetime as dt
import tempfile
import unittest
from pathlib import Path

from vidur import settings as S
from vidur.paths import REPO


def problems(**over) -> list[str]:
    return S.check(S._merge(S.DEFAULTS, over))


class ReadingTheFile(unittest.TestCase):
    def test_the_example_file_is_valid(self):
        s = S.load(REPO / "settings" / "vidur.example.yaml")
        self.assertEqual([c["name"] for c in s.channels("own")], ["Riya Cooks", "Riya Anime"])
        self.assertEqual(len(s.channels("watch")), 2)

    def test_a_missing_file_says_what_to_do(self):
        with self.assertRaises(S.SettingsError) as e:
            S.load("/nonexistent/vidur.yaml")
        self.assertIn("vidur.example.yaml", str(e.exception))

    def test_broken_yaml_and_wrong_shape_are_explained(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "vidur.yaml"
            f.write_text("owner: [unclosed", encoding="utf-8")
            with self.assertRaises(S.SettingsError) as e:
                S.load(f)
            self.assertIn("can't be read as YAML", str(e.exception))
            f.write_text("- just\n- a list\n", encoding="utf-8")
            with self.assertRaises(S.SettingsError) as e:
                S.load(f)
            self.assertIn("named sections", str(e.exception))

    def test_every_problem_is_reported_at_once(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "vidur.yaml"
            f.write_text("hours: {sleep: night}\nowner: {speaking_speed_wpm: fast}\n", encoding="utf-8")
            with self.assertRaises(S.SettingsError) as e:
                S.load(f)
            self.assertEqual(len(str(e.exception).splitlines()), 2)


class Defaults(unittest.TestCase):
    def test_an_empty_file_gets_all_defaults_and_is_valid(self):
        s = S.Settings({})
        self.assertEqual(problems(), [])
        self.assertEqual(s.get("hours.timezone"), "Asia/Kolkata")
        self.assertEqual(s.get("ai.writer.model"), "openai/gpt-oss-120b")
        self.assertEqual(s.channels(), [])

    def test_the_owner_s_name_comes_from_call_me(self):
        self.assertEqual(S.owner_name(S.Settings({"owner": {"call_me": " Riya "}})), "Riya")
        self.assertEqual(S.owner_name(S.Settings({})), "the owner")

    def test_the_signature_names_the_owner_and_can_be_turned_off(self):
        self.assertEqual(S.signature(S.Settings({"owner": {"call_me": "Riya"}})), "- Vidur (Riya's AI Advisor)")
        self.assertEqual(S.signature(S.Settings({})), "- Vidur (AI Advisor)", "no name: no \"'s\"")
        self.assertEqual(S.signature(S.Settings({"publish": {"signature": ""}})), "", "empty: no line")
        self.assertEqual(S.signature(S.Settings({"owner": {"call_me": "Riya"}, "publish": {"signature": "~ {owner}"}})),
                         "~ Riya")
        bad = S.check(S._merge(S.DEFAULTS, {"publish": {"signature": "a\nb"}}))
        self.assertTrue(any("publish.signature" in x for x in bad))

    def test_a_key_written_on_stays_on(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "vidur.yaml"
            f.write_text("scout:\n  jobs:\n    on: true\n    time: \"11:00\"\n  clips:\n    on: false\n")
            s = S.load(f)
        self.assertIs(s.get("scout.jobs.on"), True)
        self.assertIs(s.get("scout.clips.on"), False)
        self.assertEqual(s.get("scout.jobs.time"), "11:00")

    def test_your_values_win_and_the_rest_stays(self):
        s = S.Settings({"hours": {"morning_brief": "08:15"}, "collect": {"youtube": {"long": 10}}})
        self.assertEqual(s.get("hours.morning_brief"), "08:15")
        self.assertEqual(s.get("hours.sleep"), "22:00-06:00")
        self.assertEqual(s.get("collect.youtube"), {"long": 10, "shorts": 30, "live": 10})

    def test_sections_for_later_steps_are_kept_untouched(self):
        s = S.Settings({"linkedin": {"posts_per_week": 3}, "clip_scout": {"time": "08:00"}})
        self.assertEqual(problems(linkedin={"posts_per_week": 3}), [])
        self.assertEqual(s.get("linkedin.posts_per_week"), 3)
        self.assertEqual(s.get("nothing.here", "fallback"), "fallback")


class Channels(unittest.TestCase):
    def test_id_handle_and_links_are_all_understood(self):
        cid = "UCab-cd_efghijklmnopqrst"
        self.assertEqual(S.parse_youtube(cid), ("id", cid))
        self.assertEqual(S.parse_youtube(f"https://www.youtube.com/channel/{cid}"), ("id", cid))
        self.assertEqual(S.parse_youtube(f"https://www.youtube.com/channel/{cid}/videos"), ("id", cid))
        self.assertEqual(S.parse_youtube("@some.name-1"), ("handle", "@some.name-1"))
        self.assertEqual(S.parse_youtube("https://www.youtube.com/@SomeName/shorts"), ("handle", "@SomeName"))
        self.assertEqual(S.parse_youtube("@UCnamethatlookslikeanid00"), ("handle", "@UCnamethatlookslikeanid00"))
        for bad in ("", None, "Some Name", "UCtooshort", "youtube.com/watch?v=abc"):
            self.assertIsNone(S.parse_youtube(bad), bad)

    def test_own_and_followed_channels(self):
        s = S.Settings({"content": {"channels": [
            {"name": "ALL Things!", "youtube": "UC" + "a" * 22, "niche": "movies",
             "watch": [{"name": "Other One", "youtube": "@other"}, {"name": "Own Niche", "youtube": "@own", "niche": "tv"}],
             "news": [{"q": " big film "}]},
            {"name": "Second", "youtube": "@second", "niche": "gaming", "watch": [{"name": "Other One", "youtube": "@other"}]},
        ]}})
        own, watch = s.channels("own"), s.channels("watch")
        self.assertEqual([(c["slug"], c["role"]) for c in own], [("allthings", "own"), ("second", "own")])
        self.assertEqual(own[0]["youtube_id"], "UC" + "a" * 22)
        self.assertEqual((own[1]["youtube_id"], own[1]["handle"]), (None, "@second"))
        self.assertEqual(own[0]["news"], [{"q": "big film", "lang": "en"}])
        self.assertEqual([(c["name"], c["niche"], c["follows"]) for c in watch],
                         [("Other One", "movies", "allthings"), ("Own Niche", "tv", "allthings")],
                         "a channel followed under two of your channels is read once")

    def test_releases_are_sorted_and_dated(self):
        s = S.Settings({"releases": [{"title": "Later", "date": "2027-03-01"},
                                     {"title": "Sooner", "date": dt.date(2027, 1, 5), "niche": "movies"}]})
        self.assertEqual([(r["title"], r["date"], r["niche"]) for r in s.releases()],
                         [("Sooner", dt.date(2027, 1, 5), "movies"), ("Later", dt.date(2027, 3, 1), "")])


class ProblemsInPlainWords(unittest.TestCase):
    def one(self, expect: str, **over):
        found = problems(**over)
        self.assertEqual(len(found), 1, found)
        self.assertIn(expect, found[0])

    def test_hours(self):
        self.one("must look like \"22:00-06:00\"", hours={"sleep": "10pm to 6am"})
        self.one("must be a time like", hours={"morning_brief": "25:00"})
        self.one("not a known timezone", hours={"timezone": "India"})

    def test_weekly_plan_and_comments(self):
        self.one("plan.hours_per_day must be a number above 0", plan={"hours_per_day": 0})
        self.one("plan.hours.short must be the hours", plan={"hours": {"short": "fast"}})
        self.one("plan.times.long must be a time like", plan={"times": {"long": "7 PM"}})
        self.one("plan.good_rating must be a number from 0 to 100", plan={"good_rating": 170})
        self.one("comments.idea_asks must be a whole number", comments={"idea_asks": 0})
        self.one("daily.goal_date must be a date like 2027-02-01", daily={"goal_date": "1 Feb"})

    def test_owner_and_goals(self):
        self.one("between 80 and 400", owner={"speaking_speed_wpm": 2200})
        self.one("'goals' must be a list", goals="grow")

    def test_channels(self):
        ok = {"name": "A", "youtube": "@aaa", "niche": "x"}
        self.one("needs a name", content={"channels": [{"youtube": "@aaa"}]})
        self.one("channel id (UC…), a handle (@name)", content={"channels": [{**ok, "youtube": "my channel"}]})
        self.one("needs a 'niche'", content={"channels": [{"name": "A", "youtube": "@aaa"}]})
        self.one("same short name as 'A B'", content={"channels": [{**ok, "name": "A B"}, {**ok, "name": "ab"}]})
        self.one("watch entry 1", content={"channels": [{**ok, "watch": [{"name": "W"}]}]})
        self.one("'lang' must be en or hi", content={"channels": [{**ok, "news": [{"q": "x", "lang": "ta"}]}]})
        self.one("needs 'q'", content={"channels": [{**ok, "news": [{"lang": "en"}]}]})
        self.one("calendar 'cricket' is not known", content={"channels": [{**ok, "calendars": ["cricket"]}]})
        self.one("range like \"4-7\"", content={"ideas_per_week": {"shorts": "many"}})

    def test_releases_collect_and_ai(self):
        self.one("a date like 2026-12-18", releases=[{"title": "Film", "date": "18 Dec"}])
        self.one("from 0 to 50", collect={"youtube": {"long": 80}})
        self.one("collect.keep_days", collect={"keep_days": 0})
        self.one("ai.writer needs a service", ai={"writer": {"service": "claude", "model": "x"}})
        self.one("500 or more", ai={"max_tokens_per_call": 100})

    def test_small_parsers(self):
        self.assertEqual(S.parse_hhmm("07:05"), 425)
        self.assertIsNone(S.parse_hhmm("7am"))
        self.assertEqual(S.parse_range("4-7"), (4, 7))
        self.assertEqual(S.parse_range(3), (3, 3))
        self.assertIsNone(S.parse_range("7-4"))


if __name__ == "__main__":
    unittest.main()


class InsideHermes(unittest.TestCase):
    """Hermes carries ruamel.yaml, not PyYAML: the settings must read the same either way."""

    def test_falls_back_to_ruamel(self):
        import sys
        import types
        from unittest import mock
        from vidur import settings as settings_mod

        import yaml as real_yaml           # kept before PyYAML is hidden below

        class FakeYAML:                     # what ruamel's YAML(typ="safe") does, enough for this test
            def __init__(self, typ=None, pure=False):
                assert typ == "safe"

            def load(self, text):
                return real_yaml.safe_load(text)
        ruamel = types.ModuleType("ruamel")
        ruamel_yaml = types.ModuleType("ruamel.yaml")
        ruamel_yaml.YAML = FakeYAML
        ruamel.yaml = ruamel_yaml
        with mock.patch.dict(sys.modules, {"yaml": None, "ruamel": ruamel, "ruamel.yaml": ruamel_yaml}):
            self.assertEqual(settings_mod._read_yaml("a: 1\nb: [x, y]\n"), {"a": 1, "b": ["x", "y"]})
        with mock.patch.dict(sys.modules, {"yaml": None, "ruamel": None, "ruamel.yaml": None}):
            with self.assertRaises(settings_mod.SettingsError):
                settings_mod._read_yaml("a: 1")

    def test_the_channel_and_the_advisor(self):
        from vidur import settings as settings_mod
        base = settings_mod._merge(settings_mod.DEFAULTS, {})
        for good in ("@riyacooks", "-1001234567890", ""):
            self.assertEqual(settings_mod.check({**base, "publish": {"telegram_channel": good}}), [], good)
        problems = settings_mod.check({**base, "publish": {"telegram_channel": "https://t.me/x"}})
        self.assertIn("publish.telegram_channel must be", problems[0])
        self.assertEqual(settings_mod.Settings({}).get("ai.advisor.service"), "nvidia")

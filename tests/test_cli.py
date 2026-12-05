import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from vidur import cli, net, paths

from .helpers import ALL_SECRETS, ENV, NOW, Base, data, settings, typical_youtube


class CommandLine(Base):
    """The commands, run the way a person would, against a data folder of their own and the fake internet."""

    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        (self.home / "vidur.yaml").write_text(yaml.safe_dump(settings().data, allow_unicode=True), encoding="utf-8")
        env = mock.patch.dict(os.environ, {**ENV, "HOME": str(self.home)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.yt = typical_youtube(self.net)
        self.net.on("news.google.com", body=data("news.xml"))
        self.net.on("hl=hi", body=data("news_hi.xml"))
        self.net.on("trends.google.com", body=data("trends.xml"))
        self.net.on("graphql.anilist.co", lambda call: net.Response(
            200, data(f"anilist_page{json.loads(call['body'])['variables']['page']}.json")))
        for name, value in (("time.sleep", None), ("time.time", NOW)):     # no waiting, and a fixed "now"
            patch = mock.patch(name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--home", str(self.home), *argv])
        return code, out.getvalue() + err.getvalue()

    def test_check(self):
        code, text = self.run_cli("check")
        self.assertEqual(code, 0)
        self.assertIn("Settings are fine", text)
        self.assertIn("2 channel(s) of yours, 1 you follow, 2 news searches, 1 release date(s).", text)

    def test_bad_settings_are_listed_and_nothing_else_happens(self):
        (self.home / "vidur.yaml").write_text("hours: {sleep: night}\n", encoding="utf-8")
        for command in ("check", "status", "collect", "brief"):
            code, text = self.run_cli(command)
            self.assertEqual(code, 2, command)
            self.assertIn("✗ hours.sleep 'night' must look like", text)
        self.assertFalse((self.home / "vidur.db").exists())
        self.assertEqual(self.net.calls, [])

    def test_status_before_and_after_a_collect(self):
        code, text = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("groq: 3 key(s): API_KEY_1, API_KEY_2, GROQ_API_KEY", text)
        self.assertIn("youtube: 1 key(s): YOUTUBE_API_KEY", text)
        self.assertIn("never. Run: python -m vidur collect", text)
        self.assertEqual(self.net.calls, [], "status never goes online")

        code, text = self.run_cli("collect")
        self.assertEqual(code, 0, text)
        self.assertEqual([line[:9] for line in text.splitlines()], ["✓ youtube", "✓ news: 2", "✓ trends:", "✓ calenda", "✓ analyti",
                                                                   "✓ comment", "✓ github:", "✓ instagr"])

        code, text = self.run_cli("status")
        self.assertIn("Database: 3 channels, 26 videos, 26 view readings, 10 news and calendar items.", text)
        self.assertIn("youtube: 17 points (daily cap 10,000)", text)
        self.assertIn("✓ youtube: 10 Jan 06:30, 1 min ago. 3 channels, 26 videos, from api", text)

    def test_collect_only_and_a_wrong_name(self):
        code, text = self.run_cli("collect", "--only", "news, trends")
        self.assertEqual((code, len(text.splitlines())), (0, 2))
        self.assertEqual(self.yt.api_calls, 0)
        code, text = self.run_cli("collect", "--only", "reddit")
        self.assertEqual(code, 2)
        self.assertIn("Not a part of the collect: reddit", text)

    def test_a_failed_part_gives_a_failing_exit_code(self):
        self.net.on("trends.google.com", status=503)
        code, text = self.run_cli("collect")
        self.assertEqual(code, 1)
        self.assertIn("✗ trends: 0 trends, 0 new; 1 problem(s): HTTP 503", text)

    def test_brief(self):
        self.run_cli("collect")
        code, text = self.run_cli("brief")
        self.assertEqual(code, 0)
        self.assertIn("== Riya Cooks (cooking) ==", text)
        self.assertIn("Tadka Lab: \"We Tried 100 Year Old Chaat\"", text)

    def test_no_key_is_ever_printed_or_stored(self):
        """Every command, with services that fail and echo the key back, and nothing shows or keeps a key."""
        def echo_key(call):
            sent = " ".join(str(v) for v in call["headers"].values())
            return net.Response(500, f"server error while handling {sent}".encode())

        def crash(call):
            raise OSError(f"connection lost: {call['headers']}")
        shown = ""
        for failure in (None, echo_key, crash):
            if failure:
                self.net.on("googleapis.com/youtube/v3/", failure)
                self.net.on("news.google.com", failure)
            for command in (["status"], ["check"], ["collect"], ["brief"], ["collect", "--only", "youtube"]):
                shown += self.run_cli(*command)[1]
        stored = b"".join(f.read_bytes() for f in self.home.iterdir() if f.is_file())
        self.assertIn("server error while handling", shown, "the failing replies did reach the output")
        for secret in ALL_SECRETS:
            self.assertNotIn(secret, shown)
            self.assertNotIn(secret.encode(), stored)

    def test_the_data_folder_is_found_by_itself(self):
        with mock.patch.dict(os.environ, {"VIDUR_HOME": "/somewhere/else"}):
            self.assertEqual(paths.home(), Path("/somewhere/else"))
            self.assertEqual(paths.home("/given"), Path("/given"))
        with mock.patch.object(paths, "REPO", self.home / "repo"):
            self.assertEqual(paths.home(), self.home / ".hermes" / "vidur", "the server's place when nothing else is set")
            (self.home / "repo" / "private").mkdir(parents=True)
            (self.home / "repo" / "private" / "vidur.yaml").write_text("{}", encoding="utf-8")
            self.assertEqual(paths.home(), self.home / "repo" / "private", "the laptop's place inside the repo")


class NoRealInternet(Base):
    def test_a_test_that_reaches_an_unknown_address_is_caught(self):
        with self.assertRaises(net.NetError):
            net.get("https://example.test/anything")
        self.assertEqual(self.net.unexpected, ["https://example.test/anything"])
        self.net.unexpected.clear()      # this one was on purpose

    def test_every_call_names_a_plain_reader_not_the_owner(self):
        self.net.on("example.test", body="ok")
        net.get("https://example.test/a")
        net.post_json("https://example.test/b", {"x": 1})
        for call in self.net.calls:
            agent = call["headers"]["User-Agent"].lower()
            self.assertNotIn("vidur", agent)
            self.assertIn("feed-reader", agent)


if __name__ == "__main__":
    unittest.main()

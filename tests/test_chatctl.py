"""1.15.0: what his chat can change and run (chatctl.py), and the four chat tools (his word, 9 Dec 2026: "I don't want
to hear or see the necessary tool not have problem")."""
import json
import types

import pytest

from vidur import chatctl, db, settings as settings_mod
from vidur.publish import igpost

YAML = """instagram:
  posts:
    accounts:
      allthings:
        times: ["10:00", "15:00", "20:00"]
        topic: films
      gamingthings:
        times: ["10:30", "15:30", "20:30"]
        topic: games
scout:
  news:
    on: true
"""


@pytest.fixture
def home(tmp_path):
    (tmp_path / "vidur.yaml").write_text(YAML, encoding="utf-8")
    return tmp_path


def load(home):
    return settings_mod.load(home / "vidur.yaml")


def test_one_more_post_a_day_is_one_more_time_and_undo_takes_it_back(home):
    s = load(home)
    got = chatctl.change(s, home, "instagram.posts.accounts.gamingthings.times", '["10:30", "15:30", "20:30", "22:00"]')
    assert got["old"] == ["10:30", "15:30", "20:30"] and got["new"] == ["10:30", "15:30", "20:30", "22:00"]
    assert load(home).get("instagram.posts.accounts.gamingthings.times")[-1] == "22:00"
    assert "22:00" not in (home / "vidur.yaml").read_text(), "his own file and its notes stay as they are"
    chatctl.undo(load(home), home)
    assert load(home).get("instagram.posts.accounts.gamingthings.times") == ["10:30", "15:30", "20:30"]


def test_words_become_the_settings_type(home):
    s = load(home)
    assert chatctl.change(s, home, "scout.news.on", "off")["new"] is False
    assert chatctl.change(load(home), home, "instagram.posts.accounts.allthings.times", "9:00, 21:00")["new"] == \
        ["09:00", "21:00"]
    assert chatctl.change(load(home), home, "instagram.memes.per_day", "3")["new"] == 3


def test_what_must_not_change_from_the_chat_is_refused(home):
    s = load(home)
    for bad in ("ai.writer.model", "keys.file", "limits.groq.calls_per_day", "instagram.media.repo",
                "scout.jobs.apply"):
        with pytest.raises(chatctl.ChatError):
            chatctl.change(s, home, bad, "x")
    with pytest.raises(chatctl.ChatError, match="not a time"):
        chatctl.change(s, home, "instagram.posts.accounts.allthings.times", "[\"25:00\"]")
    with pytest.raises(chatctl.ChatError, match="takes"):
        chatctl.change(s, home, "scout.news.on", "[1, 2]")
    assert not (home / chatctl.OVERLAY).exists(), "nothing was kept"


def test_a_broken_chat_file_never_stops_vidur(home):
    (home / chatctl.OVERLAY).write_text("{not json", encoding="utf-8")
    assert load(home).get("scout.news.on") is True
    (home / chatctl.OVERLAY).write_text(json.dumps({"values": {"hours.sleep": "nonsense"}}), encoding="utf-8")
    assert load(home).get("hours.sleep") == "22:00-06:00", "changes that no longer pass are left out"


def test_show_lists_a_group_and_what_can_change(home):
    s = load(home)
    lines = chatctl.shown(s, home, "instagram.posts.accounts.allthings")
    assert any(x.startswith("instagram.posts.accounts.allthings.times = ") for x in lines)
    assert any(x.startswith("Can change:") for x in chatctl.shown(s, home))


def test_an_ai_job_gets_another_model_from_the_chat_and_undo_brings_it_back(home):
    """1.16.0 (his word, 9 Dec 2026: "I want Vidur server to control with that, the whole Vidur")."""
    s = load(home)
    assert s.get("ai.writer")["reasoning"] == "medium"
    got = chatctl.change(s, home, "ai.writer", '{"service": "gemini", "model": "gemini-3.5-flash"}')
    assert got["new"]["service"] == "gemini" and got["new"]["model"] == "gemini-3.5-flash"
    writer = load(home).get("ai.writer")
    assert (writer["service"], writer["model"], writer.get("reasoning")) == ("gemini", "gemini-3.5-flash", None), \
        "the old groq model's reasoning doesn't carry over"
    assert settings_mod.check(load(home).data) == []
    assert chatctl.shown(load(home), home, "ai.writer") == [
        'ai.writer = {"service": "gemini", "model": "gemini-3.5-flash", "reasoning": null}']
    chatctl.undo(load(home), home)
    assert load(home).get("ai.writer")["service"] == "groq"
    got = chatctl.change(load(home), home, "ai.meme_judge",
                         {"service": "groq", "model": "openai/gpt-oss-120b", "reasoning": "high", "spare": "backup"})
    assert got["new"]["spare"] == "backup" and got["new"]["reasoning"] == "high"


def test_an_ai_job_takes_only_a_known_service_and_a_model_name(home):
    s = load(home)
    for bad, says in (('{"service": "openai", "model": "gpt-5"}', "must be one of groq, gemini, nvidia"),
                      ("gemini-3.5-flash", "takes the service and the model together"),
                      ('{"service": "gemini", "model": "gemini 3.5 flash"}', "exact name"),
                      ('{"service": "gemini", "model": "x", "key": "AIza-FAKE"}', "not key"),
                      ('{"service": "nvidia", "model": "x", "reasoning": "high"}', "only for groq and gemini"),
                      ('{"service": "gemini", "model": "x", "reasoning": "a lot"}', "minimal, low, medium, high"),
                      ('{"service": "groq", "model": "x", "spare": "meme_writer"}', "another AI role")):
        with pytest.raises(chatctl.ChatError, match=says):
            chatctl.change(s, home, "ai.meme_writer" if "spare" in bad else "ai.writer", bad)
    assert not (home / chatctl.OVERLAY).exists(), "nothing was kept"


def test_linkedins_tap_rule_changes_from_the_chat(home):
    s = load(home)
    assert s.get("linkedin.needs_tap") is True
    assert chatctl.change(s, home, "linkedin.needs_tap", "false")["new"] is False
    assert chatctl.change(load(home), home, "linkedin.auto_minutes", "30")["new"] == 30
    assert load(home).get("linkedin.needs_tap") is False and load(home).get("linkedin.auto_minutes") == 30
    with pytest.raises(chatctl.ChatError):
        chatctl.change(load(home), home, "linkedin.auto_minutes", "500")
    chatctl.undo(load(home), home)
    chatctl.undo(load(home), home)
    assert load(home).get("linkedin.needs_tap") is True


JOBS = {"jobs": [{"id": "a1", "name": "vidur-brief", "schedule": {"kind": "cron", "expr": "0 7 * * *"}, "enabled": True},
                 {"id": "b2", "name": "vidur-publish", "schedule": {"kind": "cron", "expr": "*/5 * * * *"}},
                 {"id": "c3", "name": "someone-else", "schedule": {"kind": "cron", "expr": "0 1 * * *"}}]}


def test_timed_jobs_are_paused_run_and_moved_through_hermes(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps(JOBS))
    calls = []

    def runner(args):
        calls.append(args[1:])
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    assert "brief: 0 7 * * *" in chatctl.job("list", "", path=path, runner=runner)
    assert "someone-else" not in chatctl.job("list", "", path=path, runner=runner), "only Vidur's own jobs"
    chatctl.job("run", "morning brief", path=path, runner=runner)
    chatctl.job("time", "brief", "8:30am", path=path, runner=runner)
    chatctl.job("pause", "posting", path=path, runner=runner)
    assert calls == [["cron", "run", "a1"], ["cron", "edit", "a1", "--schedule", "30 8 * * *"], ["cron", "pause", "b2"]]
    with pytest.raises(chatctl.ChatError, match="more than once a day"):
        chatctl.job("time", "publish", "9pm", path=path, runner=runner)
    with pytest.raises(chatctl.ChatError, match="No timed job"):
        chatctl.job("run", "someone else", path=path, runner=runner)


def test_only_vidurs_safe_commands_run_from_the_chat(tmp_path):
    seen = []

    def runner(args):
        seen.append(args[1:])
        return types.SimpleNamespace(returncode=0, stdout="fine", stderr="")

    assert chatctl.run_command("timing gaming", runner=runner, root=tmp_path) == "fine"
    assert chatctl.run_command("python -m vidur memes moments", runner=runner, root=tmp_path) == "fine"
    assert seen == [["-m", "vidur", "timing", "gaming"], ["-m", "vidur", "memes", "moments"]]
    for bad in ("connect youtube", "publish-due", "rm -rf /", "memes trial 5", "memes library files",
                "status --home /etc", "linkedin"):
        with pytest.raises(chatctl.ChatError):
            chatctl.run_command(bad, runner=runner, root=tmp_path)


def test_clock_words():
    assert chatctl._clock("8pm") == "20:00" and chatctl._clock("8:30 am") == "08:30" and chatctl._clock("21:05") == \
        "21:05" and chatctl._clock("12am") == "00:00" and chatctl._clock("later") == ""


def test_make_now_finds_the_account_and_waits_for_his_tap(home, monkeypatch):
    s = load(home)
    conn = db.connect(":memory:")
    made = {}

    def fake_make(settings, conn_, home_, pool, slug, slot, now, topic="", wait=False, **kw):
        made.update(slug=slug, topic=topic, wait=wait, slot=slot)
        return 7

    monkeypatch.setattr(igpost, "make", fake_make)
    line = chatctl.make_now(s, conn, home, None, "post", "Gaming Things", "GTA 6 trailer", now=1_800_000_000,
                            send=lambda *a: "")
    assert made == {"slug": "gamingthings", "topic": "GTA 6 trailer", "wait": True, "slot": 1_800_003_600}
    assert "tap Post" in line
    line = chatctl.make_now(s, conn, home, None, "post", "allthings", "a film", at="9pm", now=1_800_000_000,
                            send=lambda *a: "")
    assert made["wait"] is False and "goes out at 9:00 PM" in line
    with pytest.raises(chatctl.ChatError, match="No Instagram account"):
        chatctl.make_now(s, conn, home, None, "post", "cooking page", "x", send=lambda *a: "")


def test_a_meme_below_the_bar_is_said_so(home, monkeypatch):
    from vidur.publish import memes
    s = load(home)
    conn = db.connect(":memory:")

    def fake_make(settings, conn_, home_, pool, slug, slot, now, topic="", wait=False, **kw):
        conn_.execute("INSERT INTO drafts (id, target, text, state, created_at, made_by) VALUES (9, 'instagram', 'x', 'shown', 1, 'ai')")
        conn_.execute("INSERT INTO ig_posts (draft_id, account, slot_at, made) VALUES (9, ?, ?, ?)",
                      (slug, slot, json.dumps({"meme": {"below_bar": True}})))
        return 9

    monkeypatch.setattr(memes, "make", fake_make)
    line = chatctl.make_now(s, conn, home, None, "meme", "gamingthings", "ZeroLag", now=1_800_000_000,
                            send=lambda *a: "")
    assert line.startswith("Meme #9") and line.endswith(chatctl.BELOW)


def test_the_background_make_carries_his_words(tmp_path):
    got = []
    chatctl.start_make("meme", "gamingthings", "ZeroLag in Bigg Boss", "", root=tmp_path, starter=got.append)
    assert got[0][1:] == ["-m", "vidur", "make", "meme", "gamingthings", "ZeroLag", "in", "Bigg", "Boss", "--tell"]


def test_the_chat_tools_change_and_run_things_only_on_his_own_turn(home, monkeypatch):
    from tests.test_plugin import load_plugin
    plugin = load_plugin()
    monkeypatch.setenv("VIDUR_HOME", str(home))
    plugin._HEARD["text"] = ""                          # a timed job, or words from a web page
    for tool, params in ((plugin.tool_settings, {"action": "change", "setting": "scout.news.on", "value": "off"}),
                         (plugin.tool_jobs, {"action": "pause", "job": "brief"}),
                         (plugin.tool_command, {"command": "status"}),
                         (plugin.tool_make, {"kind": "meme", "account": "gamingthings", "topic": "x"})):
        assert tool(params)["reply"] == "", tool.__name__
    assert not (home / chatctl.OVERLAY).exists()
    plugin._HEARD["text"] = "turn off the tech news watch"
    got = plugin.tool_settings({"action": "change", "setting": "scout.news.on", "value": "off"})
    assert got["reply"].startswith("Changed:") and load(home).get("scout.news.on") is False
    assert "Can change" in plugin.tool_settings({"action": "show"})["reply"]

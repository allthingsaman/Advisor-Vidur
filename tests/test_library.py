"""Vidur 1.14.0, the meme template library and its map (his words, 8 Dec 2026: "download all of them, the GIF and the
images … categorize them … map them as their description … how famous this template in India"). All offline: imgflip,
the AI and the embedding model are pretended."""
from __future__ import annotations

import json
from pathlib import Path

from vidur import db, settings as S
from vidur.publish import library
from .helpers import pool as make_pool

LIST_PAGE = """<div class="mt-boxes"><div class="mt-box">
  <h3 class="mt-title"><a title="Drake Hotline Bling Meme" href="/meme/Drake-Hotline-Bling">Drake Hotline Bling</a></h3>
  <div class="mt-img-wrap"><a href="/meme/Drake-Hotline-Bling"><img class="shadow" alt="x" src="//i.imgflip.com/4/30b1gx.jpg"/></a></div>
</div><div class="mt-box">
  <h3 class="mt-title"><a title="Two Buttons Meme" href="/meme/Two-Buttons">Two Buttons</a></h3>
  <div class="mt-img-wrap"><a href="/meme/Two-Buttons"><img class="shadow" alt="x" src="//i.imgflip.com/4/1g8my4.jpg"/></a></div>
</div></div>"""
GIF_PAGE = """<div class="mt-box"><h3 class="mt-title">
  <a title="Disappearing kid gif Meme" href="/memetemplate/222516354/Disappearing-kid-gif">Disappearing kid gif</a></h3>
  <div class="mt-img-wrap"><a href="/x"><img class="shadow" src="//i.imgflip.com/2/3ohapu.jpg"/></a>
  <div class="mt-animated-label">animated</div></div></div>"""
DETAILS = """<h1>Drake Hotline Bling Meme Template</h1><div>also called: drakeposting, drake no yes, drake faces</div>
<div>Template ID: 181913649</div><div>Format: jpg</div><div>Dimensions: 1200x1200 px</div>"""


class R:
    def __init__(self, status=200, text="", body=b""):
        self.status, self.text, self.body = status, text, body or text.encode()


def conn():
    c = db.connect(":memory:")
    return c


def card(**kw):
    base = {"known": 0.9, "meaning": "choosing the fun thing over the boring one", "scene": "a rapper in a video",
            "structure": "choice", "feeling": "smug", "situations": ["rejecting-and-approving"],
            "fits": "rejecting one option and approving another", "not_fits": "a story with a twist",
            "line": "", "slots": ["rejected", "approved"], "india": 5, "pages": "both", "lasting": "evergreen",
            "harm": False, "example": "Padhai / BGMI"}
    return {**base, **kw}


def test_the_list_pages_are_read_in_order_with_gifs_marked():
    got = library.parse_list(LIST_PAGE, "imgflip")
    assert [(t["name"], t["code"], t["slug"], t["kind"]) for t in got] == [
        ("Drake Hotline Bling", "30b1gx", "Drake-Hotline-Bling", "still"),
        ("Two Buttons", "1g8my4", "Two-Buttons", "still")]
    gif = library.parse_list(GIF_PAGE, "imgflip-gif")
    assert gif[0]["kind"] == "gif" and gif[0]["code"] == "3ohapu" and gif[0]["slug"].startswith("222516354/")


def test_a_whole_list_is_fetched_until_an_empty_page_slowly():
    pages = {1: LIST_PAGE, 2: LIST_PAGE.replace("30b1gx", "aaaaaa").replace("1g8my4", "bbbbbb"), 3: "<html></html>"}
    asked, slept = [], []

    def get(url):
        asked.append(url)
        return R(text=pages[int(url.rsplit("=", 1)[1])])

    got = library.fetch_list("imgflip", get=get, sleep=slept.append)
    assert [t["rank"] for t in got] == [1, 2, 3, 4] and len(asked) == 3
    assert slept and all(s >= library.PAUSE for s in slept)            # never hammers imgflip


def test_a_template_page_gives_its_other_names_and_size():
    d = library.parse_details(DETAILS)
    assert d["aliases"][:2] == ["drakeposting", "drake no yes"] and d["format"] == "jpg"
    assert (d["width"], d["height"]) == (1200, 1200)


def test_listing_keeps_the_indian_shelf_and_marks_new_rows_listed():
    c = conn()
    c.execute("INSERT INTO meme_templates (id, line, state) VALUES ('two-buttons', 'Ek line', 'ready')")
    library.listed(c, [{**t, "rank": i + 1} for i, t in enumerate(library.parse_list(LIST_PAGE, "imgflip"))], 1)
    rows = {r["id"]: dict(r) for r in c.execute("SELECT * FROM meme_templates")}
    assert rows["two-buttons"]["line"] == "Ek line"                         # the shelf's row is untouched
    assert rows["two-buttons-1g8my4"]["origin"] == "imgflip"                 # imgflip's gets its own id
    assert rows["drake-hotline-bling"]["state"] == "listed" and rows["drake-hotline-bling"]["rank"] == 1


def test_a_card_is_held_to_the_fixed_lists():
    c = library.clean_card({"known": 3, "structure": "Two Panel", "feeling": "very happy", "situations":
                            ["fan war", "made-up-thing", "price_shock", "spoilers", "nostalgia"], "india": 9,
                            "pages": "everyone", "harm": "yes", "slots": ["a", "b"]})
    assert c["known"] == 1 and c["structure"] == "reaction" and c["feeling"] == ""
    assert c["situations"] == ["fan-war", "price-shock", "spoilers"]         # three at most, only from the list
    assert c["india"] == 5 and c["pages"] == "none" and c["harm"] is False   # "yes" is not true


def test_writing_a_card_looks_at_the_picture_first_and_tells_the_writer():
    told = {}

    class Reply:
        def __init__(self, text):
            self.text, self.service, self.model = text, "groq", "openai/gpt-oss-120b"

    def see(prompt, image, **kw):
        return Reply('{"panels": 2, "faces": [{"where": "top", "feeling": "disgust"}], "words": false}')

    def ask(prompt, **kw):
        told["prompt"] = prompt
        return card(), Reply("{}")

    t = {"short": "Drake Hotline Bling", "aliases": '["drakeposting"]', "rank": 1, "uses_global": 1593000}
    got = library.write_card(S.Settings({}), make_pool(), t, b"jpeg", see=see, ask=ask)
    assert '"disgust"' in told["prompt"] and "1,593,000 memes" in told["prompt"] and "drakeposting" in told["prompt"]
    assert got["structure"] == "choice" and got["looks"]["panels"] == 2 and got["by"] == "groq/openai/gpt-oss-120b"


def test_fingerprints_pack_small_and_come_back():
    v = [0.5, -0.25, 0.125, 1.0]
    assert library.unpack(library.pack(v)) == v
    assert abs(library.cosine(v, v) - 1) < 1e-6 and library.cosine(v, []) == 0.0


def _mapped(c, tid, vec, **kw):
    cc = card(**{k: v for k, v in kw.items() if k in card()})
    c.execute("INSERT INTO meme_templates (id, line, origin, state) VALUES (?, '', ?, 'carded')",
              (tid, kw.get("origin", "imgflip")))
    library.save_card(c, tid, cc, 1)
    c.execute("UPDATE meme_templates SET vector = ?, last_used = ?, image = ?, checked = ? WHERE id = ?",
              (library.pack(vec), kw.get("last_used"), kw.get("image", f"{tid}.jpg"), kw.get("checked", "claude"), tid))


def test_the_map_finds_the_closest_meaning_and_leaves_out_what_must_not_be_used():
    c = conn()
    _mapped(c, "drake", [1.0, 0.0, 0.0])
    _mapped(c, "two-buttons", [0.9, 0.1, 0.0])
    _mapped(c, "us-only", [1.0, 0.0, 0.0], india=1)                         # nobody in India knows it
    _mapped(c, "harmful", [1.0, 0.0, 0.0], harm=True)
    _mapped(c, "unsure", [1.0, 0.0, 0.0], known=0.3)                        # the writer wasn't sure what it is
    _mapped(c, "gaming-only", [1.0, 0.0, 0.0], pages="gaming")
    _mapped(c, "no-file", [1.0, 0.0, 0.0], image=None)                     # its file isn't on this machine yet
    _mapped(c, "not-checked", [1.0, 0.0, 0.0], checked=None)                # Claude hasn't read its card
    _mapped(c, "far", [0.0, 0.0, 1.0])
    _mapped(c, "line-only", [1.0, 0.0, 0.0], origin="shelf", image=None)   # a shelf line no picture was found for
    c.execute("UPDATE meme_templates SET state = 'no-still' WHERE id = 'line-only'")
    got = [t["id"] for t in library.find(c, "films", [1.0, 0.0, 0.0], n=3, now=10)]
    assert got == ["drake", "two-buttons", "far"]
    assert "gaming-only" in [t["id"] for t in library.find(c, "gaming", [1.0, 0.0, 0.0], now=10)]


def test_the_status_counts_on_the_map_what_the_map_would_offer():
    c = conn()
    _mapped(c, "drake", [1.0, 0.0, 0.0])
    _mapped(c, "gaming-only", [1.0, 0.0, 0.0], pages="gaming")
    _mapped(c, "not-checked", [1.0, 0.0, 0.0], checked=None)
    _mapped(c, "no-file", [1.0, 0.0, 0.0], image=None)
    _mapped(c, "us-only", [1.0, 0.0, 0.0], india=1)
    assert "imgflip: 5 (4 files, 5 carded, 5 mapped, 2 on the map)" in library.status(c)


def test_the_map_holds_back_a_template_used_in_the_last_three_days():
    c = conn()
    now = 10 * 86400
    _mapped(c, "drake", [1.0, 0.0, 0.0], last_used=now - 3600)
    _mapped(c, "two-buttons", [0.97, 0.03, 0.0])
    assert library.find(c, "films", [1.0, 0.0, 0.0], n=1, now=now)[0]["id"] == "two-buttons"


def test_the_indian_shelf_is_on_the_map_without_an_india_score():
    c = conn()
    c.execute("INSERT INTO meme_templates (id, line, state, pages, vector) VALUES ('control-uday', 'Control Uday', "
              "'ready', 'both', ?)", (library.pack([1.0, 0.0]),))
    assert [t["id"] for t in library.find(c, "films", [1.0, 0.0], now=1)] == ["control-uday"]


def test_cards_ship_in_a_file_and_land_on_another_machines_shelf(tmp_path):
    a = conn()
    a.execute("INSERT INTO meme_templates (id, line, origin, kind, code, rank, state) VALUES "
              "('drake-hotline-bling', '', 'imgflip', 'still', '30b1gx', 1, 'carded')")
    library.save_card(a, "drake-hotline-bling", card(), 5)
    a.execute("UPDATE meme_templates SET vector = ? WHERE id = 'drake-hotline-bling'", (library.pack([0.5, 0.5]),))
    assert library.export(a, tmp_path / "cards" / library.CARDS) == 1
    pic = library.file_of(tmp_path, {"origin": "imgflip", "code": "30b1gx", "kind": "still"})
    pic.parent.mkdir(parents=True)
    pic.write_bytes(b"jpeg")
    b = conn()
    b.execute("INSERT INTO meme_templates (id, line, origin, uses, score) VALUES ('drake-hotline-bling', '', "
              "'imgflip', 7, 0.4)")
    assert library.sync(b, tmp_path, 9) == 1
    row = dict(b.execute("SELECT * FROM meme_templates WHERE id = 'drake-hotline-bling'").fetchone())
    assert row["structure"] == "choice" and row["image"] == str(pic) and library.unpack(row["vector"]) == [0.5, 0.5]
    assert row["uses"] == 7 and row["score"] == 0.4                        # what this machine learned stays
    assert library.sync(b, tmp_path, 9) == 0                               # the same file is not read twice


def test_the_embedding_call_asks_nvidia_for_one_fingerprint_per_text(monkeypatch):
    from vidur import ai, net
    sent = {}

    class Resp:
        status = 200

        def json(self):
            return {"data": [{"index": 1, "embedding": [0, 1]}, {"index": 0, "embedding": [1, 0]}]}

    def post(url, body, headers, timeout=60):
        sent.update(url=url, body=body)
        return Resp()

    monkeypatch.setattr(net, "post_json", post)
    got = ai.embed(["a", "b"], settings=S.Settings({}), pool=make_pool(env={"NVIDIA_API_KEY": "nvapi-pretend-123456"}),
                   kind="query")
    assert got == [[1.0, 0.0], [0.0, 1.0]] and sent["body"]["input_type"] == "query"
    assert sent["url"].endswith("/v1/embeddings") and sent["body"]["model"] == "nvidia/nemotron-3.5-embed-1b"


STREAM = """<div class='base-unit'><a class='base-img-link' href='/i/ag7zgj'><img class='base-img'
 src='//i.imgflip.com/ag7zgj.jpg' alt='Anakin Padme 4 Panel | I&#039;M GOING TO THE GYM; FOR REAL THIS TIME, RIGHT? |
 image tagged in anakin padme 4 panel | made w/ Imgflip meme maker'/></a>
<div class='base-img' data-src='//i.imgflip.com/ag7zgj.jpg' data-alt='Anakin Padme 4 Panel | again'></div>
<img class='base-img' src='//i.imgflip.com/anjxi7.jpg' alt='Money = Life | Hospitals; Now give me 100,000 dollars |
 image tagged in anakin padme 4 panel,hospitals | made w/ Imgflip meme maker'/>
<img class='base-img' src='//i.imgflip.com/zzzzzz.jpg' alt='Artists nowadays | image tagged in memes | made w/ Imgflip'/>
<img class='base-img' src='//i.imgflip.com/anjxi7.jpg' alt='Money = Life | the same meme twice | made w/ Imgflip'/>
</div>"""


def test_the_real_memes_on_a_template_are_read_from_its_page():
    got = library.parse_examples(STREAM, "Anakin Padme 4 Panel")
    assert got == ["I'M GOING TO THE GYM; FOR REAL THIS TIME, RIGHT?",          # the template's name is no title
                   "Money = Life — Hospitals; Now give me 100,000 dollars"]      # a picture with no words is left out
    asked = []

    def get(url):
        asked.append(url)
        return R(200, STREAM if "top-365d" in url else "")

    t = {"slug": "322841258/Anakin-Padme-4-Panel", "short": "Anakin Padme 4 Panel"}
    assert library.fetch_examples(t, get=get, sleep=lambda s: None) == got
    assert asked == ["https://imgflip.com/meme/322841258/Anakin-Padme-4-Panel?sort=top-365d",
                     "https://imgflip.com/meme/322841258/Anakin-Padme-4-Panel"]   # under five: the newest ones too


def test_a_card_is_written_from_the_real_memes_and_a_kept_look_is_not_looked_at_again():
    told = {}

    class Reply:
        text, service, model = "{}", "groq", "openai/gpt-oss-120b"

    def see(prompt, image, **kw):
        raise AssertionError("the kept look is used")

    def ask(prompt, **kw):
        told.update(prompt=prompt, system=kw["system"])
        return card(), Reply()

    t = {"short": "Anakin Padme 4 Panel", "looks": '{"panels": 4}',
         "examples": json.dumps(["I'M GOING TO THE GYM; FOR REAL THIS TIME, RIGHT?"])}
    got = library.write_card(S.Settings({}), make_pool(), t, b"jpeg", see=see, ask=ask)
    assert "- I'M GOING TO THE GYM; FOR REAL THIS TIME, RIGHT?" in told["prompt"] and '"panels": 4' in told["prompt"]
    assert "trust the real captions" in told["system"] and "9/11" in told["prompt"]
    assert got["looks"] == {"panels": 4}
    assert "none found" in library.CARD_PROMPT.format(**{k: "x" for k in ("name", "aliases", "rank", "uses", "kind",
                                                     "looks", "structures", "feelings", "situations")},
                                                      examples="none found")


def test_recard_writes_a_carded_template_again_with_its_real_memes_once(tmp_path, monkeypatch):
    c = conn()
    pic = tmp_path / "a.jpg"
    pic.write_bytes(b"jpeg")
    for tid, checked in (("anakin", None), ("fixed-by-hand", "claude")):
        c.execute("INSERT INTO meme_templates (id, line, origin, kind, slug, rank, state, image, checked) VALUES "
                  "(?, '', 'imgflip', 'still', ?, 1, 'carded', ?, ?)", (tid, tid, str(pic), checked))
        library.save_card(c, tid, card(known=0.2), 1)
    monkeypatch.setattr(library, "fetch_examples", lambda t: ["SO FAR SO GOOD; RIGHT?"])
    monkeypatch.setattr(library, "write_card", lambda settings, pool, t, pic, role="writer": {
        **card(known=0.9), "looks": {}, "by": "x", "seen": t["examples"]})
    out = library.command(S.Settings({}), c, tmp_path, make_pool(), ["recard", "5"], now=7)
    assert "anakin" in out and "fixed-by-hand" not in out                    # a card fixed by hand stays as it is
    row = dict(c.execute("SELECT known, examples FROM meme_templates WHERE id = 'anakin'").fetchone())
    assert row["known"] == 0.9 and json.loads(row["examples"]) == ["SO FAR SO GOOD; RIGHT?"]
    assert library.command(S.Settings({}), c, tmp_path, make_pool(), ["recard", "5"], now=8) == \
        "No template waits for a card."                                    # once is enough


def test_a_machine_with_the_cards_fetches_the_files_a_few_a_run_and_gives_up_on_a_dead_one(tmp_path):
    c = conn()
    for tid, code, rank in (("drake", "30b1gx", 1), ("gone", "dead00", 2), ("buttons", "1g8my4", 3)):
        _mapped(c, tid, [1.0, 0.0], image=None)
        c.execute("UPDATE meme_templates SET code = ?, rank = ?, kind = 'still' WHERE id = ?", (code, rank, tid))
    _mapped(c, "unsure", [1.0, 0.0], image=None, known=0.2)                 # off the map: never fetched
    asked = []

    def get(url):
        asked.append(url)
        return R(404) if "dead00" in url else R(200, body=b"j" * 600)

    assert library.fetch_missing(c, tmp_path, most=2, get=get, sleep=lambda s: None) == 1
    assert not any("unsure" in u for u in asked)
    assert library.file_of(tmp_path, {"origin": "imgflip", "code": "30b1gx", "kind": "still"}).is_file()
    for _ in range(3):
        library.fetch_missing(c, tmp_path, most=2, get=get, sleep=lambda s: None)
    rows = {r["id"]: dict(r) for r in c.execute("SELECT id, image, state FROM meme_templates")}
    assert rows["buttons"]["image"] and rows["gone"]["state"] == "off" and not rows["gone"]["image"]


def _generator_page(user_id: int) -> str:
    drake = [{"type": "text", "x": 612, "y": 12, "w": 576, "h": 576, "font_color": "#000000",
              "outline_color": "#ffffff", "text_align": "center", "vertical_align": "middle"},
             {"x": 612, "y": 612, "w": 576, "h": 576, "force_caps": True},             # an old box: no "type"
             {"type": "image", "x": 1, "y": 1, "w": 9, "h": 9}]                       # a sticker, not words
    memes = {"0": {"id": 181913649, "name": "Drake Hotline Bling", "w": 1200, "h": 1200,
                   "url_name": "Drake-Hotline-Bling", "default_settings": json.dumps(drake)},
             "U": {"id": 322841258, "name": "Anakin Padme 4 Panel", "w": 768, "h": 768,
                   "default_settings": json.dumps([{"x": 8, "y": 276, "w": 373, "h": 107}])}}
    return f"<script>usermemeID={user_id};memes={json.dumps(memes)};</script>"


def test_a_templates_own_text_spots_come_from_its_generator_page():
    got = library.parse_spots(_generator_page(0), "Drake-Hotline-Bling")
    assert [(s["x"], s["y"], s["w"], s["color"], s["valign"], s["caps"]) for s in got] == [
        (0.51, 0.01, 0.48, "#000000", "middle", False), (0.51, 0.51, 0.48, "#ffffff", "top", True)]  # no picture box
    page = _generator_page(322841258)
    assert [s["x"] for s in library.parse_spots(page, "322841258/Anakin-Padme-4-Panel")] == [0.0104]
    assert library.parse_spots("<html>nothing</html>", "Drake-Hotline-Bling") == []

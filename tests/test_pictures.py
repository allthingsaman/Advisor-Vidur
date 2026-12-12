"""The photo under an Instagram post and its look (Vidur 1.2.0): where the photo comes from (TMDB, Steam, the story's
own page, the web search's pictures), what is never used (other people's social posts, small pictures), how a look is
chosen, and that every look is a 1080 x 1080 post. All against a pretend internet: no keys, no network."""
from __future__ import annotations

import io
import json
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from vidur import db, net, websearch
from vidur.publish import card, igpost, picture

from .helpers import NOW, Base, settings

TMDB_V3 = "0123456789abcdef0123456789abcdef"
TMDB_V4 = "eyJhbGciOiJIUzI1NiJ9.FAKE.FAKE"


NOW_YEAR = __import__("datetime").date.today().year     # TMDB's "recent" is read against today


def jpeg_bytes(w: int, h: int) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 90, 60)).save(buf, "JPEG")
    return buf.getvalue()


def png_bytes(w: int, h: int) -> bytes:
    """A real (tiny-file) PNG of any size, built without Pillow."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"\x00" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def pil_bytes(w: int, h: int, fmt="JPEG", **kw) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "#336699").save(buf, fmt, **kw)
    return buf.getvalue()


def has_pil() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


class Sizes(Base):
    def test_png_jpeg_and_webp_sizes_are_read_from_the_header(self):
        self.assertEqual(picture.size_of(png_bytes(1280, 720)), (1280, 720))
        self.assertIsNone(picture.size_of(b"GIF89a....."))
        self.assertIsNone(picture.size_of(b"<html>not a picture</html>"))
        vp8x = b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x0a\x00\x00\x00" + b"\x10\x00\x00\x00" + \
            (1919).to_bytes(3, "little") + (1079).to_bytes(3, "little")
        self.assertEqual(picture.size_of(vp8x), (1920, 1080))
        if not has_pil():
            self.skipTest("no Pillow in this Python for the JPEG and WebP files")
        self.assertEqual(picture.size_of(pil_bytes(1600, 900)), (1600, 900))
        self.assertEqual(picture.size_of(pil_bytes(800, 1200, "JPEG", progressive=True)), (800, 1200))
        self.assertEqual(picture.size_of(pil_bytes(1000, 700, "WEBP")), (1000, 700))
        self.assertEqual(picture.size_of(pil_bytes(900, 600, "WEBP", lossless=True)), (900, 600))

    def test_the_lead_picture_of_a_page(self):
        page = '<head><meta content="/img/a.jpg?x=1&amp;y=2" property="og:image"><meta name="twitter:image" ' \
               'content="https://t.example/b.jpg"></head>'
        self.assertEqual(picture.lead_picture(page, "https://news.example/story/1"),
                         "https://news.example/img/a.jpg?x=1&y=2", "joined to the page and unescaped")
        self.assertEqual(picture.lead_picture('<meta name="twitter:image" content="https://t.example/b.jpg">', "x"),
                         "https://t.example/b.jpg", "twitter:image when there is no og:image")
        self.assertEqual(picture.lead_picture("<html><title>none</title></html>", "https://a.example/"), "")


class Names(Base):
    def test_a_wrong_picture_is_worse_than_none(self):
        same = [("Star Harbour Part Two", "Star Harbour: Part Two"), ("Rani 2", "Rani 2: The Return"),
                ("Moth Kingdom Silkthread", "Moth Kingdom: Silkthread"), ("Ghost of Yotei", "Ghost of Yōtei"),
                ("Fast & Brave", "Fast and Brave"), ("Ember Crown III", "Ember Crown 3")]
        other = [("Grand Racer VI", "Grand Racer: Vice Port – The Definitive Edition"), ("Grand Racer VI", "Grand Racer V"),
                 ("Star Harbour Part Three", "Star Harbour: Part Two"), ("Rani: Doomsday", "Rani: Endgame"),
                 ("Heroes", "The Heroes"), ("GR 6", "Grand Racer VI"), ("Rani 2", "Rani")]
        for a, b in same:
            self.assertTrue(picture._similar(a, b), (a, b))
        for a, b in other:
            self.assertFalse(picture._similar(a, b), (a, b))

    def test_logos_icons_and_the_search_services_own_picture_are_never_used(self):
        for url in ("https://site.example/images/logo.png", "https://site.example/static/site-logo.svg.png",
                    "https://site.example/favicon-512.png", "https://cdn.example/img/placeholder.jpg",
                    "https://tavily.com/og-image.png", "https://www.nebius.com/share.png", "ftp://a.example/b.jpg"):
            self.assertFalse(picture._usable(url), url)
        for url in ("https://img.example/2026/12/iconic-scene.jpg", "https://cdn.example/news/story-17.jpg?x=logo"):
            self.assertTrue(picture._usable(url), url)


class Sources(Base):
    def test_tmdb_with_the_v3_key_takes_the_matching_title_backdrop_first(self):
        self.net.on("api.themoviedb.org/3/search/movie", body={"results": [
            {"title": "Something Else Entirely", "backdrop_path": "/wrong.jpg"},
            {"title": "Star Harbour: Part Two", "backdrop_path": "/back.jpg", "poster_path": "/poster.jpg"}]})
        got = picture.from_tmdb(TMDB_V3, "Star Harbour Part Two", "movie")
        self.assertEqual(got, [(picture.TMDB_IMG + "original/back.jpg", "TMDB · Star Harbour: Part Two", "TMDB"),
                               (picture.TMDB_IMG + "w780/poster.jpg", "TMDB · Star Harbour: Part Two (poster)", "TMDB")])
        call = self.net.calls[-1]
        self.assertEqual((call["query"]["api_key"], call["query"]["query"]), (TMDB_V3, "Star Harbour Part Two"))
        self.assertNotIn("Authorization", call["headers"])

    def test_tmdb_with_the_v4_token_and_a_person(self):
        self.net.on("api.themoviedb.org/3/search/person", body={"results": [
            {"name": "Arjun Vale", "media_type": "person", "profile_path": "/arjun.jpg"}]})
        got = picture.from_tmdb(TMDB_V4, "Arjun Vale", "person")
        self.assertEqual(got, [(picture.TMDB_IMG + "h632/arjun.jpg", "TMDB · Arjun Vale", "TMDB")])
        call = self.net.calls[-1]
        self.assertEqual(call["headers"]["Authorization"], f"Bearer {TMDB_V4}")
        self.assertNotIn("api_key", call["query"])

    def test_tmdb_is_tried_three_times_when_the_connection_drops(self):
        tries = []

        def flaky(call):
            tries.append(call["url"])
            if len(tries) < 3:
                raise net.NetError("Connection reset by peer")
            return net.Response(200, b'{"results": [{"title": "Rani 2", "backdrop_path": "/r.jpg"}]}')
        self.net.on("api.themoviedb.org", flaky)
        old, picture.WAIT = picture.WAIT, 0
        self.addCleanup(lambda: setattr(picture, "WAIT", old))
        self.assertEqual(picture.from_tmdb(TMDB_V3, "Rani 2", "movie")[0][0], picture.TMDB_IMG + "original/r.jpg")
        self.assertEqual(len(tries), 3)
        tries.clear()
        self.net.on("api.themoviedb.org", lambda call: (tries.append(1), (_ for _ in ()).throw(net.NetError("down")))[1])
        with self.assertRaises(net.NetError):
            picture.from_tmdb(TMDB_V3, "Rani 2", "movie")
        self.assertEqual(len(tries), 3, "three tries, then the next source")

    def test_picture_servers_are_credited_to_their_site(self):
        self.assertEqual(picture._pretty("https://m.media-amazon.com/images/M/x.jpg"), "IMDb")
        self.assertEqual(picture._pretty("https://i.ytimg.com/vi/x/maxresdefault.jpg"), "YouTube")
        self.assertEqual(picture._pretty("https://i.pcmag.com/a.jpg"), "pcmag.com")

    def test_tmdb_with_no_match_gives_nothing(self):
        self.net.on("api.themoviedb.org/3/search/tv", body={"results": [{"name": "A Different Show",
                                                                          "backdrop_path": "/x.jpg"}]})
        self.assertEqual(picture.from_tmdb(TMDB_V3, "Riverside Town", "tv"), [])
        self.net.on("api.themoviedb.org/3/search/tv", status=401, body={"status_message": "Invalid API key"})
        self.assertEqual(picture.from_tmdb(TMDB_V3, "Riverside Town", "tv"), [])

    def test_steam_gives_the_hero_art_then_its_screenshots(self):
        self.net.on("store.steampowered.com/api/storesearch", body={"items": [
            {"id": 111, "name": "Another Game"}, {"id": 4455660, "name": "EMBER CROWN"}]})
        self.net.on("store.steampowered.com/api/appdetails", body={"4455660": {"data": {"publishers": ["Ember Games"], "screenshots": [
            {"path_full": "https://cdn.example/s1.jpg"}, {"path_full": "https://cdn.example/s2.jpg"},
            {"path_full": "https://cdn.example/s3.jpg"}]}}})
        got = picture.from_steam("Ember Crown")
        self.net.on("store.steampowered.com/api/storesearch", body={"items": [
            {"id": 7, "name": "Ember Crown: Ashen Edition Soundtrack"}, {"id": 4455660, "name": "Ember Crown"}]})
        self.assertEqual(picture.from_steam("Ember Crown")[0][0], picture.STEAM_CDN + "4455660/library_hero.jpg",
                         "the exact name before a longer one")
        self.assertEqual([u for u, _, _ in got], [picture.STEAM_CDN + "4455660/library_hero.jpg",
                                                  "https://cdn.example/s1.jpg", "https://cdn.example/s2.jpg",
                                                  "https://cdn.example/s3.jpg"], "up to five: room for variety (1.9.1)")
        self.assertEqual(got[0][1:], ("Steam · EMBER CROWN", "Ember Games"), "the publisher's art is credited to them")

    def test_search_pictures_leave_out_social_posts(self):
        got = picture.from_search(["https://lookaside.instagram.com/a.jpg", "https://scontent.fbcdn.net/b.jpg",
                                   "https://pbs.twimg.com/c.jpg", "https://i.redd.it/d.jpg", "data:image/png;x",
                                   {"url": "https://www.gamesite.example/e.jpg"}, "https://img.news.example/f.png"])
        self.assertEqual(got, [("https://www.gamesite.example/e.jpg", "gamesite.example", "gamesite.example"),
                               ("https://img.news.example/f.png", "img.news.example", "news.example")])

    def test_a_news_page_is_credited_by_its_own_name(self):
        self.net.on("pcmag.example/story", body='<meta property="og:site_name" content="PC Mag"><meta property="og:image" '
                                                'content="https://i.pcmag.example/a.jpg">')
        self.net.on("plain.example/story", body='<meta property="og:image" content="https://cdn.plain.example/b.jpg">')
        got = picture.from_pages(["https://www.pcmag.example/story", "https://plain.example/story"])
        self.assertEqual(got, [("https://i.pcmag.example/a.jpg", "pcmag.example", "PC Mag"),
                               ("https://cdn.plain.example/b.jpg", "plain.example", "plain.example")])

    def test_his_projects_picture_is_the_biggest_one_in_its_readme(self):
        self.net.on("api.github.com/users/riya/repos", body=[{"name": "Advisor-Riya"}, {"name": "RiyaFork", "fork": True},
                                                             {"name": "ClipKaro"}])
        self.net.on("api.github.com/repos/riya/Advisor-Riya/readme", body=(
            '<p><img src="docs/images/face.png" width="150"></p>\n![build](https://img.shields.io/badge/ok-green.svg)\n'
            '![the tab](docs/images/shot.png)\n![a card](./docs/images/card.png)\n![again](docs/images/shot.png)'))
        raw = "raw.githubusercontent.com/riya/Advisor-Riya/HEAD/docs/images/"
        self.net.on(raw + "face.png", body=png_bytes(280, 280))
        self.net.on(raw + "shot.png", body=png_bytes(1600, 1720))
        self.net.on(raw + "card.png", body=png_bytes(1200, 1200))
        self.net.on("img.shields.io", body=b"<svg></svg>")
        self.assertEqual(picture.repo_of("riya", "ClipKaro"), "ClipKaro")
        self.assertEqual(picture.repo_of("riya", "Riya"), "Advisor-Riya", "the repo that has the project's name")
        self.assertEqual(picture.repo_of("riya", "Nothing"), "")
        got = picture.from_repo("riya", "Riya")
        self.assertEqual([u.rsplit("/", 1)[1] for u, _, _ in got], ["shot.png", "card.png"], "biggest first, small ones out")
        self.assertEqual(got[0][1:], ("GitHub · Advisor-Riya", "Advisor-Riya on GitHub"))
        picture._FETCHED.clear()
        self.net.calls.clear()
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(home)]))
        s = settings()
        s.data.setdefault("business", {})["github_user"] = "riya"
        found = picture.find(s, home, {"project": "Riya"}, {}, [], [], "li-1", environ={}, order=("repo",))
        self.assertEqual((found["source"], found["by"], found["size"]), ("repo", "Advisor-Riya on GitHub", [1600, 1720]))
        self.assertEqual(len(self.net.urls("shot.png")), 1, "each picture is downloaded once")
        self.assertIsNone(picture.find(settings(), home, {"project": "Riya"}, {}, [], [], "li-2", environ={},
                                       order=("repo",)), "no GitHub user set: no repo picture")

    def test_a_film_never_gets_art_from_drawing_sites(self):
        self.assertTrue(picture.art_host("https://mir-s3-cdn-cf.behance.net/project_modules/hd/x.png"))
        self.assertTrue(picture.art_host("https://cdna.artstation.com/p/assets/images/x.jpg"))
        self.assertTrue(picture.art_host("https://i.pinimg.com/736x/x.jpg"))
        self.assertFalse(picture.art_host("https://image.tmdb.org/t/p/original/x.jpg"))
        self.assertFalse(picture.art_host("https://img.news.example/behance.net.jpg"), "the site, not the file name")
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(home)]))
        for host in ("cdn-cf.behance.net", "img.news.example"):
            self.net.on(host, body=jpeg_bytes(1200, 800))
        urls = ["https://mir-s3-cdn-cf.behance.net/a.jpg", "https://img.news.example/b.jpg"]
        film = picture.gather(settings(), home, {"subject": "Ramayana", "subject_kind": "movie"}, {}, [], urls,
                              "p-1", environ={}, order=("search",))
        self.assertEqual([p["url"] for p in film], ["https://img.news.example/b.jpg"],
                         "his word, 12 Dec 2026: 'This is not from Ramayan movie'")
        other = picture.gather(settings(), home, {"subject": "Delhi food fest", "subject_kind": "other"}, {}, [], urls,
                               "p-2", environ={}, order=("search",))
        self.assertEqual(len(other), 2, "fan art stays welcome for the rest")

    def test_a_films_year_comes_from_tmdb(self):
        self.net.on("api.themoviedb.org/3/search/movie", body={"results": [
            {"title": "Ramayana: The Legend of Prince Rama", "release_date": "1997-11-03"},
            {"title": "Ramayana: Rise of a Legend", "release_date": f"{NOW_YEAR}-11-05"}]})
        self.assertEqual(picture.film_year(settings(), "Ramayana", "movie", {"TMDB_API_KEY": TMDB_V3}), str(NOW_YEAR))
        self.assertEqual(picture.film_year(settings(), "Ramayana", "game", {"TMDB_API_KEY": TMDB_V3}), "")
        self.assertEqual(picture.film_year(settings(), "Ramayana", "movie", {}), "", "no key: no year")

    def test_the_web_search_returns_its_pictures_in_the_same_one_search(self):
        self.net.on("api.tavily.com", body={"results": [{"title": "A", "url": "https://a.example", "content": "x"},
                                                        {"title": "Tavily knowledge", "content": "about a company",
                                                         "url": "https://tavily.com/knowledge/company/x"}],
                                            "images": ["https://img.example/1.jpg", {"url": "https://img.example/2.jpg"},
                                                       "not-a-link"] + [f"https://img.example/{n}.jpg"
                                                                        for n in range(3, 12)]})
        s = settings()
        results, images, why = websearch.search_full(s, self.conn, "ember crown dlc", 5, NOW,
                                                     environ={"TAVILY_API_KEY": "tvly-FAKE"}, images=True)
        self.assertEqual((why, [r["url"] for r in results]), ("", ["https://a.example"]), "never the service's own page")
        self.assertEqual(images[:2], ["https://img.example/1.jpg", "https://img.example/2.jpg"])
        self.assertEqual(len(images), 8, "eight pictures at most")
        self.assertIn('"include_images": true', self.net.calls[-1]["body"].decode())
        websearch.search(s, self.conn, "ember crown", 5, NOW, environ={"TAVILY_API_KEY": "tvly-FAKE"})
        self.assertNotIn("include_images", self.net.calls[-1]["body"].decode(), "only when asked")


class Find(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.home)]))
        self.s = settings()
        self.story = {"title": "Star Harbour Part Two trailer is out", "url": "https://news.example/harbour"}

    def find(self, answer, images=(), results=(), environ=None):
        return picture.find(self.s, self.home, answer, self.story, list(results), list(images), "riya-1",
                            environ={} if environ is None else environ)

    def test_tmdb_comes_first_for_a_film_when_there_is_a_key(self):
        self.net.on("api.themoviedb.org", body={"results": [{"title": "Star Harbour: Part Two", "backdrop_path": "/b.jpg"}]})
        self.net.on("image.tmdb.org", body=png_bytes(1280, 720))
        got = self.find({"subject": "Star Harbour: Part Two", "subject_kind": "movie"},
                        environ={"TMDB_API_KEY": TMDB_V3})
        self.assertEqual((got["source"], got["credit"], got["size"]), ("tmdb", "TMDB · Star Harbour: Part Two", [1280, 720]))
        self.assertTrue(got["path"].endswith("out/instagram/photos/riya-1.png"))
        self.assertEqual(Path(got["path"]).read_bytes()[:4], b"\x89PNG")
        self.assertEqual(self.net.urls("news.example"), [], "the first good picture is enough")

    def test_no_key_skips_tmdb_and_the_story_page_is_used(self):
        self.net.on("news.example/harbour", body='<meta property="og:image" content="https://cdn.news.example/d.jpg">')
        self.net.on("cdn.news.example/d.jpg", body=png_bytes(1200, 675))
        got = self.find({"subject": "Star Harbour: Part Two", "subject_kind": "movie"})
        self.assertEqual((got["source"], got["credit"]), ("article", "news.example"))
        self.assertEqual(self.net.urls("themoviedb"), [])

    def test_a_game_goes_to_steam_and_a_story_about_other_things_does_not(self):
        self.net.on("storesearch", body={"items": [{"id": 9, "name": "Moth Kingdom: Silkthread"}]})
        self.net.on("appdetails", body={"9": {"data": {}}})
        self.net.on("steamstatic.com", body=png_bytes(1920, 620))
        got = self.find({"subject": "Moth Kingdom Silkthread", "subject_kind": "game"})
        self.assertEqual((got["source"], got["url"]), ("steam", picture.STEAM_CDN + "9/library_hero.jpg"))
        self.net.calls.clear()
        self.net.on("news.example/harbour", body="<html></html>")
        self.assertIsNone(self.find({"subject": "Delhi metro", "subject_kind": "other"},
                                    environ={"TMDB_API_KEY": TMDB_V3}))
        self.assertEqual(self.net.urls("themoviedb") + self.net.urls("steampowered"), [])

    def test_small_pictures_and_social_posts_are_never_used(self):
        self.net.on("news.example/harbour", body='<meta property="og:image" content="https://www.instagram.com/p/x.jpg">')
        self.net.on("small.example", body=png_bytes(600, 400))
        self.net.on("thin.example", body=png_bytes(1600, 300))
        self.net.on("good.example", body=png_bytes(1080, 1350))
        got = self.find({}, images=["https://small.example/a.png", "https://thin.example/b.png",
                                    "https://good.example/c.png"])
        self.assertEqual((got["source"], got["credit"], got["size"]), ("search", "good.example", [1080, 1350]))
        self.assertEqual(self.net.urls("instagram.com"), [], "another person's post is never even fetched")

    def test_not_a_picture_and_broken_links_are_passed_over(self):
        self.net.on("news.example/harbour", status=404)
        self.net.on("page.example", body="<html>a web page, not a picture</html>")
        self.net.on("down.example", lambda call: (_ for _ in ()).throw(net.NetError("timed out")))
        self.net.on("ok.example", body=png_bytes(900, 900))
        got = self.find({}, images=["https://page.example/x.jpg", "https://down.example/y.jpg",
                                    "https://ok.example/z.png"])
        self.assertEqual(got["credit"], "ok.example")

    def test_six_downloads_at_most_then_the_text_card(self):
        self.net.on("news.example/harbour", body="<html></html>")
        self.net.on("tiny.example", body=png_bytes(100, 100))
        self.assertIsNone(self.find({}, images=[f"https://tiny.example/{n}.png" for n in range(10)]))
        self.assertEqual(len(self.net.urls("tiny.example")), picture.MAX_TRIES)

    def test_the_order_follows_the_settings(self):
        self.s.data.setdefault("instagram", {})["posts"] = {"picture_from": ["search", "article"]}
        self.net.on("img.example", body=png_bytes(1000, 1000))
        got = self.find({}, images=["https://img.example/a.png"])
        self.assertEqual(got["source"], "search")
        self.assertEqual(self.net.urls("news.example"), [], "the story page comes later in this order")


class Looks(Base):
    def test_a_big_wide_photo_rotates_through_the_photo_looks(self):
        photo = {"size": [1920, 1080]}
        got = []
        for _ in range(4):
            look = igpost.choose_look(self.conn, "riya", photo, "")
            got.append(look)
            seen = db.get_meta(self.conn, igpost.LOOKS_META) or {}
            db.set_meta(self.conn, igpost.LOOKS_META, {**seen, "riya": [*(seen.get("riya") or []), look][-5:]})
        self.assertEqual(got, ["photo", "split", "framed", "photo"])
        self.assertEqual(igpost.choose_look(self.conn, "other", photo, ""), "photo", "each account has its own turn")

    def test_a_tall_poster_fills_the_square_and_a_small_photo_is_never_stretched(self):
        self.assertEqual(igpost.choose_look(self.conn, "riya", {"size": [780, 1170]}, ""), "photo")
        db.set_meta(self.conn, igpost.LOOKS_META, {"riya": ["photo"]})
        self.assertEqual(igpost.choose_look(self.conn, "riya", {"size": [780, 1170]}, ""), "split",
                         "never framed: a tall picture framed leaves the sides empty (his word, 6 Dec 2026)")
        self.assertEqual(igpost.choose_look(self.conn, "riya", {"size": [780, 1170], "second": "/b.jpg"}, ""), "pair")
        self.assertEqual(igpost.choose_look(self.conn, "riya", {"size": [800, 600]}, ""), "split")
        self.assertNotEqual(igpost.choose_look(self.conn, "riya", {"size": [800, 600]}, "40%"), "photo")

    def test_no_photo_the_number_and_text_looks_take_turns(self):
        self.assertEqual(igpost.choose_look(self.conn, "riya", None, ""), "text")
        self.assertEqual(igpost.choose_look(self.conn, "riya", None, "200 stalls"), "number")
        db.set_meta(self.conn, igpost.LOOKS_META, {"riya": ["number"]})
        self.assertEqual(igpost.choose_look(self.conn, "riya", None, "200 stalls"), "text")

    def test_the_big_number_must_come_from_the_sources(self):
        facts = "The festival has 200 stalls and 1,50,000 visitors came."
        self.assertEqual(igpost.big_number({"big_number": "200 stalls"}, facts), "200 stalls")
        self.assertEqual(igpost.big_number({"big_number": "150000 visitors"}, facts), "150000 visitors")
        self.assertEqual(igpost.big_number({"big_number": "500 stalls"}, facts), "", "made up")
        self.assertEqual(igpost.big_number({"big_number": "lots"}, facts), "", "no number in it")
        self.assertEqual(igpost.big_number({}, facts), "")

    def test_the_sunday_review_names_the_best_look(self):
        s = settings()
        s.data.setdefault("instagram", {})["posts"] = {"accounts": {"riya": {"times": ["10:00"]}}}
        for n, (look, reach) in enumerate([("photo", 900), ("photo", 700), ("text", 200)]):
            self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, media_id, posted_at, layout) "
                              "VALUES (?, 'riya', ?, 'launch', ?, ?, ?)", (n + 1, NOW - 86400, f"m{n}", NOW - 86400, look))
            self.conn.execute("INSERT INTO ig_media (id, account, reach) VALUES (?, 'riya', ?)", (f"m{n}", reach))
        line = igpost.review_lines(s, self.conn, NOW)[0]
        self.assertIn("Best look: photo (800 on average)", line)


class Drawing(Base):
    def setUp(self):
        super().setUp()
        if not has_pil():
            self.skipTest("no Pillow in this Python")
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.home)]))
        from PIL import Image
        self.photo = self.home / "photo.jpg"
        Image.new("RGB", (1600, 900), "#884422").save(self.photo, "JPEG")
        self.mark = self.home / card.MARK_FILE
        Image.new("RGB", (300, 300), "#AA3355").save(self.mark, "JPEG")

    def spec(self, look, **over):
        return {"big": "Star Harbour Part Two trailer is out with a first look at the harbour war",
                "small": "The film comes to cinemas in December 2026.", "footer": "Source: News Example · 5 Dec 2026",
                "label": "@riya.cooks", "size": list(card.INSTAGRAM), "colours": {"bg": "#06192A", "accent": "#1EA7FF"},
                "mark": str(self.mark), "layout": look, "photo": str(self.photo), "number": "3 hours",
                "out": str(self.home / f"{look}.jpg"), **over}

    def test_every_look_is_a_square_post(self):
        from PIL import Image
        for look in card.LOOKS:
            out = card.render(settings(), self.spec(look, photo=None if look == "text" else str(self.photo)))
            self.assertIsNotNone(out, look)
            with Image.open(out) as img:
                self.assertEqual((img.size, img.format), ((1080, 1080), "JPEG"), look)
                size, gap = round(1080 * 0.11), round(round(1080 * 0.074) * 0.6)
                middle = 1080 - gap - size // 2
                r, g, b = img.convert("RGB").getpixel((middle, middle))
            self.assertTrue(abs(r - 0xAA) < 12 and abs(g - 0x33) < 12 and abs(b - 0x55) < 12,
                            f"the round mark sits bottom right ({look}): {(r, g, b)}")
        self.assertIsNotNone(card.render(settings(), self.spec("number", photo=None)), "the number look needs no photo")

    def test_a_linkedin_card_over_the_news_storys_own_picture(self):
        from vidur.publish import igpost, linkedin_day, writer
        db.set_meta(self.conn, "watch_last:news", {"at": NOW, "text": (
            "Vidur · Tech news\n\n1. A new open model beats the old one\n   Hacker News · 816 points\n"
            "   For you: try it.\n   https://blog.example/model\n\n2. Something else\n   https://else.example/x")})
        item = linkedin_day.TECH_NOTE + "A new open model beats the old one (Hacker News)"
        self.assertEqual(writer.news_link(self.conn, item), "https://blog.example/model")
        self.assertEqual(writer.news_link(self.conn, "Work log, ClipKaro (2027-01-10): x"), "")
        self.net.on("blog.example/model", body='<meta property="og:site_name" content="The Blog">'
                                               '<meta property="og:image" content="https://img.blog.example/m.png">')
        self.net.on("img.blog.example/m.png", body=png_bytes(1400, 800))
        spec = {"big": "Open models keep getting better", "small": "A new one beat the old one this week.",
                "footer": "Riya", "mark": str(self.mark), "out": str(self.home / "out" / "linkedin" / "card-1.png")}
        out = writer._photo_card(settings(), self.conn, self.home, item, "", "Riya", spec, NOW)
        from PIL import Image
        with Image.open(out) as img:
            self.assertEqual((out.endswith(".jpg"), img.size), (True, (1200, 1200)))
        self.assertEqual(list((self.home / "out" / "instagram" / "photos").iterdir()), [], "the photo is not kept")
        self.assertEqual((db.get_meta(self.conn, igpost.LOOKS_META) or {}).get("_linkedin"), ["split"], "800 px high: not stretched")
        self.assertIsNone(writer._photo_card(settings(), self.conn, self.home, "His own words for this post: x", "",
                                             "Riya", spec, NOW), "nothing to find a picture from: the plain card")

    def test_a_post_from_his_own_idea_gets_a_picture_of_what_it_is_about(self):
        import os
        from vidur.publish import writer
        keys = self.home / "keys.env"
        keys.write_text("TAVILY_API_KEY=tvly-FAKE\n")
        os.environ["VIDUR_KEYS_FILE"] = str(keys)
        self.addCleanup(lambda: os.environ.pop("VIDUR_KEYS_FILE", None))
        self.net.on("api.tavily.com", body={"results": [{"title": "Ember Crown", "url": "https://games.example/ember",
                                                         "content": "x"}],
                                            "images": ["https://img.example/ember.jpg"]})
        self.net.on("games.example/ember", body="<html><head><title>Ember Crown</title></head></html>")
        self.net.on("img.example/ember.jpg", body=png_bytes(1600, 900))
        spec = {"big": "What a game taught me", "small": "A plain line.", "footer": "Riya", "mark": str(self.mark),
                "out": str(self.home / "out" / "linkedin" / "card-3.png")}
        item = "His own words for this post: what Ember Crown taught me about shipping"
        out = writer._photo_card(settings(), self.conn, self.home, item, "", "Riya", spec, NOW,
                                 {"subject": "Ember Crown", "subject_kind": "other"})
        self.assertIsNotNone(out, "his idea names a thing: its picture, found with one web search")
        self.assertIn('"Ember Crown"', next(c for c in self.net.calls if "tavily" in c["url"])["body"].decode())
        self.assertEqual(websearch.used_today(settings(), self.conn, NOW, "websearch_day:linkedin"), 1)
        out = writer._photo_card(settings(), self.conn, self.home, item, "", "Riya", spec, NOW,
                                 {"subject": "", "subject_kind": "other"})
        self.assertIsNotNone(out, "no subject: a background photo, never the plain card (1.8.4)")
        asked = [json.loads(c["body"])["query"] for c in self.net.calls if "tavily" in c["url"]]
        self.assertEqual(asked[-1], writer.BACKGROUND + " photo", "the AI named no background: a laptop with code")
        self.assertEqual(websearch.used_today(settings(), self.conn, NOW, "websearch_day:linkedin"), 2)

    def test_a_screenshot_from_his_readme_is_always_framed(self):
        from vidur.publish import writer
        shot = self.home / "shot.jpg"
        from PIL import Image
        Image.new("RGB", (1600, 1500), "#223344").save(shot, "JPEG")
        found = {"path": str(shot), "by": "Advisor-Riya on GitHub", "size": [1600, 1500], "source": "repo"}
        real = writer.picture.find
        writer.picture.find = lambda *a, **k: found
        self.addCleanup(lambda: setattr(writer.picture, "find", real))
        spec = {"big": "Riya 1.2 ships", "small": "Pictures on every post.", "footer": "Riya", "mark": str(self.mark),
                "out": str(self.home / "out" / "linkedin" / "card-2.png")}
        self.assertIsNotNone(writer._photo_card(settings(), self.conn, self.home, "Work log, Riya (2027-01-10): x", "",
                                                "Riya", spec, NOW))
        from vidur.publish import igpost
        self.assertEqual((db.get_meta(self.conn, igpost.LOOKS_META) or {}).get("_linkedin"), ["framed"])

    def test_what_the_font_cannot_draw_is_swapped_for_its_plain_form(self):
        self.assertEqual(card.drawable("Take\u2011Two’s Pokémon – 3\u00a0hours • ₹500 ×2 \u200bnow"),
                         "Take-Two’s Pokemon - 3 hours · Rs 500 x2 now")
        self.assertEqual(card.drawable("Plain words, 100% fine: “quoted” · and…"), "Plain words, 100% fine: “quoted” · and…")

    def test_a_photo_that_cannot_be_opened_gives_no_card_so_the_text_look_is_drawn(self):
        broken = self.home / "broken.jpg"
        broken.write_bytes(b"\xff\xd8not really a jpeg")
        self.assertIsNone(card.render(settings(), self.spec("photo", photo=str(broken))))
        self.assertIsNone(card.render(settings(), self.spec("split", photo=str(self.home / "missing.jpg"))))
        self.assertIsNotNone(card.render(settings(), self.spec("text", photo=None)))

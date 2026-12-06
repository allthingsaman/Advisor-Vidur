import unittest

from vidur import db
from vidur.score import outliers, stories

from .helpers import DAY, NOW, OWN, WATCH


def add(conn, vid, views, age_days, kind="long", channel=OWN, status=None, at=NOW):
    db.save_video(conn, {"id": vid, "channel_id": channel, "kind": kind, "title": f"Video {vid}",
                         "published_at": int(NOW - age_days * DAY), "views": views, "status": status}, at)


class Outliers(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)
        for cid, name in ((OWN, "Riya Cooks"), (WATCH, "Tadka Lab")):
            db.save_channel(self.conn, {"id": cid, "slug": name.lower(), "name": name, "role": "x", "niche": "x"}, NOW)

    def test_normal_is_the_median_of_settled_videos_of_one_kind(self):
        for i, views in enumerate([100, 200, 300, 400, 5000]):
            add(self.conn, f"l{i}", views, age_days=10 + i)
        add(self.conn, "young", 99999, age_days=1)                    # still climbing: not part of the normal
        add(self.conn, "soon", 0, age_days=5, status="upcoming")      # a stream that hasn't happened
        add(self.conn, "hidden", None, age_days=6)
        add(self.conn, "s0", 7, age_days=10, kind="short")
        self.assertEqual(outliers.normal(self.conn, OWN, "long", NOW), (300, 5))
        self.assertEqual(outliers.normal(self.conn, OWN, "short", NOW), (7, 1))
        self.assertEqual(outliers.normal(self.conn, OWN, "live", NOW), (None, 0))

    def test_normal_looks_only_at_the_newest_thirty(self):
        for i in range(40):
            add(self.conn, f"l{i}", 1000 if i < 30 else 1, age_days=4 + i)
        self.assertEqual(outliers.normal(self.conn, OWN, "long", NOW), (1000, 30))

    def test_the_normal_uses_videos_from_after_24_aug_2026_once_there_are_five(self):
        # NOW is 10 Jan 2027: 24 Aug 2026 is 139 days back.
        for i in range(10):
            add(self.conn, f"old{i}", 100, age_days=150 + i)                 # counted the old way
        for i in range(4):
            add(self.conn, f"new{i}", 1000, age_days=10 + i)
        self.assertEqual(outliers.normal_info(self.conn, OWN, "long", NOW), {"median": 100, "base": 14, "mixed": True},
                         "4 newer videos aren't enough: all 14, and it says it is mixed")
        add(self.conn, "new4", 1000, age_days=20)
        self.assertEqual(outliers.normal_info(self.conn, OWN, "long", NOW), {"median": 1000, "base": 5, "mixed": False})
        self.assertFalse(outliers.recent(self.conn, OWN, NOW, days=30)[0]["mixed"])
        before = NOW - 200 * DAY                                             # a normal as of June 2026: never mixed
        self.assertEqual(outliers.normal_info(self.conn, OWN, "long", before)["mixed"], False)

    def test_score_is_views_over_normal(self):
        for i in range(6):
            add(self.conn, f"l{i}", 1000, age_days=10 + i)
        add(self.conn, "hit", 4200, age_days=2)
        add(self.conn, "old-hit", 9000, age_days=30)      # an old hit is one of the 7 the normal stands on
        got = outliers.recent(self.conn, OWN, NOW, days=7)
        self.assertEqual([(v["id"], v["score"], v["normal"], v["base"], v["age_days"]) for v in got],
                         [("hit", 4.2, 1000, 7, 2.0)], "only the last 7 days are listed")

    def test_a_channel_too_new_gets_no_score(self):
        for i in range(4):
            add(self.conn, f"l{i}", 10, age_days=5 + i)
        add(self.conn, "new", 500, age_days=1)
        (v,) = outliers.recent(self.conn, OWN, NOW, days=3)
        self.assertEqual((v["score"], v["base"]), (None, 4))

    def test_a_normal_of_zero_gives_no_score(self):
        for i in range(6):
            add(self.conn, f"l{i}", 0, age_days=5 + i)
        add(self.conn, "new", 50, age_days=1)
        self.assertIsNone(outliers.recent(self.conn, OWN, NOW, days=3)[0]["score"])

    def test_shorts_are_compared_with_shorts(self):
        for i in range(6):
            add(self.conn, f"l{i}", 10000, age_days=5 + i)
            add(self.conn, f"s{i}", 100, age_days=5 + i, kind="short")
        add(self.conn, "new-short", 900, age_days=1, kind="short")
        self.assertEqual(outliers.recent(self.conn, OWN, NOW, days=3)[0]["score"], 9.0)

    def test_speed_is_views_gained_per_hour(self):
        add(self.conn, "v", 1000, age_days=1)
        self.assertIsNone(outliers.speed(self.conn, "v"), "one reading is not a speed")
        add(self.conn, "v", 1900, age_days=1, at=NOW + 2 * 3600)
        self.assertEqual(outliers.speed(self.conn, "v"), 450.0)

    def test_standouts_across_channels_best_first(self):
        for i in range(6):
            add(self.conn, f"a{i}", 1000, age_days=5 + i)
            add(self.conn, f"b{i}", 50000, age_days=5 + i, channel=WATCH)
        add(self.conn, "a-hit", 3000, age_days=1)
        add(self.conn, "b-hit", 400000, age_days=2, channel=WATCH)
        add(self.conn, "b-plain", 60000, age_days=2, channel=WATCH)
        got = outliers.standouts(self.conn, [OWN, WATCH], NOW, days=7, min_score=1.5)
        self.assertEqual([(v["channel"], v["id"], v["score"]) for v in got],
                         [("Tadka Lab", "b-hit", 8.0), ("Riya Cooks", "a-hit", 3.0)])


def h(title, publisher, hours_ago=1.0):
    return {"title": title, "publisher": publisher, "published_at": int(NOW - hours_ago * 3600), "url": f"u/{title[:5]}"}


class Stories(unittest.TestCase):
    def test_the_same_news_from_three_outlets_is_one_story(self):
        got = stories.fold([
            h("Street food vendors get new hygiene rating from March", "C", 5),
            h("Delhi's oldest chaat shop turns 100, queues stretch a kilometre", "A", 3),
            h("Oldest chaat shop in Delhi turns 100 as queues stretch for a kilometre", "B", 1),
            h("Chaat shop in Delhi turns 100: the oldest in the city", "A", 2),
        ])
        self.assertEqual([(s["title"][:22], s["outlets"], s["headlines"]) for s in got],
                         [("Oldest chaat shop in D", 2, 3), ("Street food vendors ge", 1, 1)])
        self.assertEqual(got[0]["newest"], NOW - 3600)

    def test_the_words_searched_for_prove_nothing(self):
        both = [h("Avengers Doomsday India box office record", "A"), h("Avengers Doomsday India box office opening", "B")]
        self.assertEqual(len(stories.fold(both)), 1, "without knowing the search, these look like one story")
        self.assertEqual(len(stories.fold(both, stories.words("Avengers Doomsday India box office"))), 2)

    def test_a_shared_headline_pattern_is_not_a_shared_story(self):
        got = stories.fold([
            h("Best Portable Monitors India: 5 USB-C Picks for 2026", "A"),
            h("Best Projector for Home in India (2026): 10 Picks", "B"),
            h("How many cars can you register in GTA 6?", "C"),
            h("Can You Play GTA 6 on PlayStation Portal in India?", "D"),
            h("Ramayana Box Office Collection Day 27", "E"),
            h("Another Film Box Office Collection Day 26", "E"),
        ], stories.words("GTA 6 India box office"))
        self.assertEqual(len(got), 6)

    def test_the_very_same_headline_twice_is_one_story(self):
        got = stories.fold([h("New Anime on Netflix", "A"), h("New anime on Netflix!", "B")])
        self.assertEqual([(s["outlets"], s["headlines"]) for s in got], [(2, 2)])

    def test_hindi_headlines_fold_too(self):
        got = stories.fold([
            h("दिल्ली की सबसे पुरानी चाट की दुकान 100 साल की हुई", "क"),
            h("100 साल की हुई दिल्ली की सबसे पुरानी चाट दुकान", "ख"),
            h("सर्दियों में गाजर का हलवा बनाने की आसान रेसिपी", "ग"),
        ])
        self.assertEqual([s["outlets"] for s in got], [2, 1])
        self.assertIn("दुकान", stories.words("चाट की दुकान"), "a Hindi word is not cut at its vowel signs")

    def test_bigger_stories_first_then_newer(self):
        got = stories.fold([h("Alpha beta gamma delta", "A", 1), h("Omega sigma kappa theta", "A", 9),
                            h("Omega sigma kappa theta today", "B", 8), h("Lambda rho tau phi", "A", 2)])
        self.assertEqual([s["title"][:5] for s in got], ["Omega", "Alpha", "Lambd"])

    def test_nothing_in_nothing_out(self):
        self.assertEqual(stories.fold([]), [])


if __name__ == "__main__":
    unittest.main()

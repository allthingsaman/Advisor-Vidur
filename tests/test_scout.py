"""The scout (step 5): Clip Scout, tech news, jobs, keyword watches, when each is due, and nothing sent twice."""
import datetime as dt

from vidur import db
from vidur.scout import clips, jobs, news, watches

from .helpers import DAY, NOW, OWN, Base, FakeYouTube, fake_groq, niche_settings, pool, rss, seed_niche

TALK, STORY = "UCtalktalktalktalktalktal", "UCstorystorystorystorysto"
MIN = 60
AT_0810 = NOW + 100 * MIN                  # NOW is 06:30 in India


def judge(system, prompt):
    if "clipping channel" in system:
        return {"verdicts": [{"id": "pod-1", "score": 9, "why": "Long talk, many standalone moments"},
                             {"id": "pod-2", "score": 3, "why": "TV show"},
                             {"id": "com-1", "score": 8, "why": "A roast with big laughs"},
                             {"id": "kid-1", "score": 9, "why": "Huge views"},
                             {"id": "open-1", "score": 7, "why": "Debate, sharp reactions"}]}
    if "why each tech story matters" in system:
        return {"lines": [{"n": 1, "why": "Directly useful for building your agent"}]}
    return {}


def clip_youtube(fake_net) -> FakeYouTube:
    yt = FakeYouTube(fake_net)
    yt.channel(TALK, "Talk Hub", subscribers=10000).channel(STORY, "Story Ghar", subscribers=900000)
    yt.channel(OWN, "Riya Cooks", subscribers=5400)
    yt.video(TALK, "pod-1", views=500000, age_days=0.5, title="Podcast with a space scientist", seconds=3600)
    yt.video(TALK, "pod-2", views=90000, age_days=0.4, title="Comedy show number 12", seconds=2700)
    yt.video(TALK, "song-1", views=900000, age_days=0.3, title="New song lyrical video", seconds=400)
    yt.video(TALK, "short-1", views=800000, age_days=0.2, title="Quick podcast moment", seconds=60)
    yt.video(STORY, "com-1", views=70000, age_days=0.6, title="Dosto ka roast night", seconds=1500)
    yt.video(STORY, "kid-1", views=900000, age_days=0.6, title="Ghost from the Gutter or Greedy Uncle?", seconds=1000,
             kids=True)
    yt.video(STORY, "toon-1", views=800000, age_days=0.6, title="Bhootiya Gaon | Hindi Kahani | Animated Story",
             seconds=1000)
    yt.video(STORY, "open-1", views=300000, age_days=0.7, title="Big debate on cricket", seconds=5400)
    yt.video(STORY, "live-1", views=50000, age_days=0.1, title="Live now: talk", seconds=0, status="live")
    yt.video(OWN, "own-1", views=40000, age_days=0.5, title="My own long video", seconds=1200)
    yt.video(STORY, "es-1", views=600000, age_days=0.5, title="Relatos de terror", seconds=3000, audio="es-MX")
    yt.search_results = {"podcast|पॉडकास्ट|interview|conversation": [("pod-1", TALK), ("pod-2", TALK), ("song-1", TALK), ("short-1", TALK)],
                         "comedy|funny|roast|stand up|standup|कॉमेडी|मजेदार": [("com-1", STORY), ("es-1", STORY), ("kid-1", STORY), ("toon-1", STORY)],
                         "": [("pod-1", TALK), ("open-1", STORY), ("live-1", STORY), ("own-1", OWN)]}
    return yt


class ClipScout(Base):
    def setUp(self):
        super().setUp()
        self.settings = niche_settings()
        self.yt = clip_youtube(self.net)
        self.pool = pool(self.conn)
        self.w = watches.get(self.settings, self.conn, "clips")

    def test_the_list_by_category_with_what_cant_be_clipped_left_out(self):
        fake_groq(self.net, judge)
        text, new = watches.run(self.settings, self.conn, self.pool, None, self.w, NOW)
        self.assertIn("PODCASTS (top 1)", text)
        self.assertIn("https://youtu.be/pod-1", text)
        self.assertIn("Why: Long talk, many standalone moments", text)
        self.assertIn("views 50x the subscriber count", text)                     # 500,000 views on 10,000 subscribers
        self.assertIn("https://youtu.be/com-1", text)
        self.assertIn("https://youtu.be/open-1", text)
        self.assertEqual(text.count("youtu.be/pod-1"), 1, "a video in two categories comes once")
        for gone in ("pod-2", "song-1", "short-1", "live-1", "own-1", "es-1", "kid-1", "toon-1"):
            # AI: 3; song; Short; live; own; Spanish; made for kids; a cartoon by its title
            self.assertNotIn(f"youtu.be/{gone}", text)
        self.assertIn("Remember (I'll say this once)", text, "the copyright warning comes with the first list")
        self.assertEqual(new, 3)
        self.assertEqual(len(self.yt.searches), 5)                # podcasts (2 lengths), comedy (2 lengths), open
        for q in self.yt.searches:
            self.assertEqual((q["order"], q["regionCode"], q["relevanceLanguage"]), ("viewCount", "IN", "hi"))
            self.assertEqual(q["publishedAfter"], "2027-01-09T01:00:00Z")      # the last 24 hours

        again, new = watches.run(self.settings, self.conn, self.pool, None, self.w, NOW + 3600)
        self.assertEqual(new, 0)
        self.assertIn("No new clippable videos today", again)
        self.assertNotIn("Remember (I'll say this once)", again, "the warning comes only once")

    def test_one_numbering_and_what_he_picked_teaches_the_judge(self):
        from vidur import learn
        asked = fake_groq(self.net, judge)
        watches.run(self.settings, self.conn, self.pool, None, self.w, NOW)
        last = db.get_meta(self.conn, "watch_last:clips")
        self.assertEqual([(i["n"], i["id"]) for i in last["items"]], [(1, "pod-1"), (2, "com-1"), (3, "open-1")])
        self.assertIn("3. Big debate on cricket", last["text"], "one numbering for the whole list")
        self.assertIn("/clip 3", last["text"])
        watches.clip(self.settings, self.conn, "2", NOW)
        learn.add_rule(self.conn, "clips: cricket wale mat bhejo")
        self.yt.video(STORY, "com-2", views=1000, age_days=0.2, title="Doosri roast night", seconds=1800)
        self.yt.video(TALK, "pod-3", views=900000, age_days=0.2, title="Another big podcast", seconds=3600)
        self.yt.search_results["comedy|funny|roast|stand up|standup|कॉमेडी|मजेदार"] = [("pod-3", TALK), ("com-2", STORY)]
        asked.clear()
        watches.run(self.settings, self.conn, self.pool, None, self.w, NOW + DAY)
        prompts = [m["content"] for b in asked for m in b["messages"] if m["role"] == "user"]
        comedy = next(p for p in prompts if "com-2" in p)
        self.assertIn("VIDEOS HE PICKED BEFORE", comedy)
        self.assertIn("Dosto ka roast night | Story Ghar | Comedy", comedy)
        self.assertIn("cricket wale mat bhejo", comedy)
        self.assertLess(comedy.index("com-2 |"), comedy.index("pod-3 |"),
                        "a channel he picked from comes first, even with fewer views")

    def test_without_the_ai_the_list_still_comes(self):
        self.net.on("api.groq.com", status=500, body="{}")
        text, new = watches.run(self.settings, self.conn, self.pool, None, self.w, NOW)
        self.assertIn("youtu.be/pod-2", text)
        self.assertIn("The AI check did not run today", text)

    def test_what_code_leaves_out(self):
        cfg = self.settings.get("scout.clips")
        base = {"title": "A long talk", "seconds": 1800, "category": "22", "live": False, "channel_id": TALK}
        self.assertTrue(clips.keep(base, cfg, set()))
        self.assertFalse(clips.keep({**base, "category": clips.MUSIC}, cfg, set()))
        self.assertFalse(clips.keep({**base, "title": "Talk #shorts"}, cfg, set()))
        self.assertFalse(clips.keep({**base, "seconds": 300}, cfg, set()))
        self.assertFalse(clips.keep({**base, "title": "Official trailer"}, cfg, set()))
        self.assertFalse(clips.keep(base, cfg, {TALK}))
        self.assertFalse(clips.keep({**base, "category": "26"}, cfg, set()))           # how-to and style: cooking
        self.assertFalse(clips.keep({**base, "title": "Divya Prem Full Episode 497"}, cfg, set()))
        self.assertFalse(clips.keep({**base, "title": "Horror Family Vlog"}, cfg, set()))
        self.assertTrue(clips.keep({**base, "title": "Delivery boy ki kahaniyaan nahi"}, cfg, set()),
                        "words, not parts")
        self.assertFalse(clips.keep({**base, "title": "Delivery boy ki kahani"}, cfg, set()), "story channels: 1.4.0")
        self.assertFalse(clips.keep({**base, "kids": True}, cfg, set()), "made for kids")
        self.assertFalse(clips.keep({**base, "title": "Bhoot wala cartoon"}, cfg, set()))
        self.assertIn("animated videos and cartoons", clips.JUDGE_SYSTEM)
        self.assertFalse(clips.keep({**base, "audio": "ko"}, cfg, set()))
        self.assertTrue(clips.keep({**base, "audio": "en-US"}, cfg, set()))
        self.assertFalse(clips.keep({**base, "was_live": True}, cfg, set()))           # a recorded selling live
        self.assertTrue(clips.keep({**base, "was_live": True, "category": clips.GAMING}, cfg, set()))


def hn(hits):
    return {"hits": [{"objectID": str(i), "title": t, "points": p, "created_at_i": at, "url": f"https://hn.example/{i}"}
                     for i, (t, p, at) in enumerate(hits)]}


class News(Base):
    def setUp(self):
        super().setUp()
        self.settings = niche_settings()
        self.w = watches.get(self.settings, self.conn, "news")

    def feeds(self, extra=()):
        self.net.on("hn.algolia.com", body=hn([("OpenAI releases new agent SDK", 450, NOW - 3 * 3600),
                                                ("A quiet little story", 40, NOW - 3600),
                                                ("Two day old story", 300, NOW - 50 * 3600)]))
        self.net.on("news.google.com", body=rss([("OpenAI releases new agent SDK for developers", "The Verge",
                                                  NOW - 2 * 3600), ("Rust 2.0 is out", "InfoQ", NOW - 5 * 3600),
                                                 *extra]))

    def test_one_story_from_many_sites_ranked_with_why_it_matters(self):
        self.feeds()
        fake_groq(self.net, judge)
        text, new = watches.run(self.settings, self.conn, pool(self.conn), None, self.w, NOW)
        first = text.split("\n\n")[1]
        self.assertIn("1. OpenAI releases new agent SDK", first)
        self.assertIn("Hacker News, The Verge", first)
        self.assertIn("450 points", first)
        self.assertIn("For you: Directly useful for building your agent", first)
        self.assertNotIn("quiet little story", text)                        # under 100 points
        self.assertNotIn("Two day old", text)
        self.assertEqual(text.count("OpenAI releases"), 1)
        self.assertEqual(new, 2)

    def test_nothing_comes_twice_not_even_with_a_new_headline(self):
        self.feeds()
        watches.run(self.settings, self.conn, None, None, self.w, NOW)
        self.feeds(extra=[("OpenAI releases a new agent SDK", "Wired", NOW - 3600)])
        text, new = watches.run(self.settings, self.conn, None, None, self.w, NOW + 3600)
        self.assertEqual(new, 0)
        self.assertIn("Nothing new since the last list", text)

    def test_a_source_that_fails_is_named_and_the_rest_still_come(self):
        self.feeds()
        self.net.on("hn.algolia.com", status=503)
        text, new = watches.run(self.settings, self.conn, None, None, self.w, NOW)
        self.assertIn("Rust 2.0 is out", text)
        self.assertIn("Problems: Hacker News: HTTP 503", text)


def remotive_job(jid, title, place="Worldwide", days=1, text="", company="Acme"):
    return {"id": jid, "url": f"https://remotive.example/{jid}", "title": title, "company_name": company,
            "tags": [], "candidate_required_location": place,
            "publication_date": dt.datetime.fromtimestamp(NOW - days * DAY, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
            "salary": "", "description": f"<p>{text}</p>"}


class Jobs(Base):
    def setUp(self):
        super().setUp()
        self.settings = niche_settings()
        self.settings.data["scout"]["jobs"].update(
            on=True, roles=["full stack", "backend"], skills=["python", "react", "node", "aws", "django"],
            places=["remote", "noida"], companies={"greenhouse": ["acme"], "lever": [], "ashby": []}, fde=False, hn=False)
        self.w = watches.get(self.settings, self.conn, "jobs")

    def boards(self, remotive_status=200):
        self.net.on("remotive.com", status=remotive_status, body={"jobs": [
            remotive_job(1, "Senior Full Stack Engineer", text="python react"),
            remotive_job(2, "Staff Backend Engineer", text="python django"),
            remotive_job(3, "Data Engineer", text="python, react, aws and django"),
            remotive_job(4, "Backend Developer", place="USA only", text="python"),
            remotive_job(5, "Full Stack Developer", days=21, text="react")]})   # 3 weeks old
        self.net.on("himalayas.app", body={"jobs": [
            {"title": "Backend Engineer (Python)", "excerpt": "Django APIs", "companyName": "Kite",
             "locationRestrictions": ["India"], "pubDate": NOW - DAY, "applicationLink": "https://himalayas.example/k",
             "guid": "hk1", "categories": [], "seniority": []},
            {"title": "Senior Full Stack Engineer", "excerpt": "", "companyName": "Acme", "locationRestrictions": [],
             "pubDate": NOW - DAY, "applicationLink": "https://himalayas.example/a", "guid": "ha1"}]})
        self.net.on("remoteok.com", body=[{"legal": "Remote OK's terms"},
                                          {"id": "77", "position": "Full Stack Developer", "company": "Nova",
                                           "location": "Worldwide", "tags": ["node", "react"], "epoch": NOW - 2 * DAY,
                                           "url": "https://remoteok.example/77", "salary_min": 50000,
                                           "salary_max": 80000, "description": "node and react"}])
        self.net.on("boards-api.greenhouse.io/v1/boards/acme", body={"jobs": [
            {"id": 9, "title": "Backend Engineer", "location": {"name": "Noida, India"},
             "updated_at": "2027-01-08T10:00:00Z", "absolute_url": "https://acme.example/9", "content": "&lt;p&gt;Go&lt;/p&gt;"}]})

    def test_only_jobs_that_fit_once_each(self):
        self.boards()
        text, new = watches.run(self.settings, self.conn, None, None, self.w, NOW)
        for kept in ("Senior Full Stack Engineer · Acme", "Backend Engineer (Python) · Kite",
                     "Full Stack Developer · Nova", "Backend Engineer · acme"):
            self.assertIn(kept, text)
        for gone in ("Staff Backend", "Backend Developer", "remotive.example/5",
                     "Data Engineer"):                    # 5 fit, but a list has scout.jobs.apply.ready (4) at most
            self.assertNotIn(gone, text)
        self.assertEqual(text.count("Senior Full Stack Engineer"), 1, "the same job on two boards comes once")
        self.assertIn("READY FOR YOU (4)", text)
        self.assertIn("· Remote OK", text)
        self.assertIn("$50000–$80000", text)
        self.assertIn("Noida, India", text)
        self.assertIn("The AI check did not run today", text)
        self.assertEqual(new, 6, "5 jobs, one of them on two boards")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM job_apps WHERE state = 'ready'").fetchone()[0], 4)
        self.assertEqual([i["n"] for i in db.get_meta(self.conn, "watch_last:jobs")["items"]], [1, 2, 3, 4])

        again, new = watches.run(self.settings, self.conn, None, None, self.w, NOW + 3600)
        self.assertEqual(new, 0)
        self.assertIn("No new job has fit", again)

    def test_fde_boards_titles_places_stretch_and_pay(self):
        from unittest import mock
        self.settings.data["scout"]["jobs"].update(fde=True, experience_years=2.5, places=["remote", "noida", "delhi"],
                                                   companies={"greenhouse": [], "lever": [], "ashby": []})
        self.net.on("remotive.com", body={"jobs": []})
        self.net.on("himalayas.app", body={"jobs": []})
        self.net.on("remoteok.com", body=[])
        self.net.on("boards-api.greenhouse.io/v1/boards/mongodb/jobs", body={"jobs": [
            {"id": 1, "title": "Forward Deployed Engineer", "location": {"name": "India"},
             "updated_at": "2027-01-08T10:00:00Z", "absolute_url": "https://mongodb.example/1"},
            {"id": 2, "title": "Account Executive", "location": {"name": "Gurugram, India"},
             "updated_at": "2027-01-08T10:00:00Z", "absolute_url": "https://mongodb.example/2"}]})
        self.net.on("boards-api.greenhouse.io/v1/boards/mongodb/jobs/1", body={
            "id": 1, "content": "You need 5+ years of software experience and talk to customers."})
        self.net.on("api.lever.co/v0/postings/palantir", status=404, body="{}")
        self.net.on("api.ashbyhq.com/posting-api/job-board/sarvam", body={"jobs": [
            {"id": "s1", "title": "Strategic Deployment Engineer", "location": "Delhi", "isRemote": True,
             "workplaceType": "OnSite", "publishedAt": "2027-01-07T10:00:00Z", "jobUrl": "https://sarvam.example/s1",
             "compensation": {"compensationTierSummary": "₹30L – ₹45L"},
             "descriptionPlain": "3-6 years of experience. Talk to customers in English and Hindi."},
            {"id": "s2", "title": "Applied AI Engineer", "location": "San Francisco", "isRemote": True,
             "workplaceType": "OnSite", "publishedAt": "2027-01-07T10:00:00Z", "jobUrl": "https://sarvam.example/s2",
             "descriptionPlain": "Python"}]})
        with mock.patch.object(jobs, "FDE_BOARDS", {"greenhouse": ["mongodb"], "lever": ["palantir"],
                                                    "ashby": ["sarvam"]}):
            got = jobs.find(self.settings, NOW, set(), environ={})
        found = {j["title"]: j for j in got["jobs"]}
        self.assertEqual(sorted(found), ["Forward Deployed Engineer", "Strategic Deployment Engineer"])
        fde, sarvam = found["Forward Deployed Engineer"], found["Strategic Deployment Engineer"]
        self.assertEqual((fde["roles"], fde["near"], fde["years"], fde["stretch"]),
                         (["forward deployed"], ["india"], 5, True))
        self.assertEqual((sarvam["remote"], sarvam["near"], sarvam["years"], sarvam["stretch"], sarvam["salary"]),
                         (False, ["delhi"], 3, False, "₹30L – ₹45L"), "isRemote was wrong: the place decides")
        self.assertEqual(got["problems"], [], "a starter board that is gone is skipped quietly")
        self.assertEqual(self.net.urls("mongodb/jobs/2"), [], "only a job whose title fits is read in full")
        listing = jobs.text(got, NOW, self.settings.tz)
        self.assertIn("India · stretch: asks 5+ years", listing)
        self.assertIn("Delhi · ₹30L – ₹45L", listing)
        self.assertEqual(jobs.asks_years("Minimum 4 yrs of relevant experience; 2+ years of experience with Go"), 4)
        self.assertIsNone(jobs.asks_years("Founded 10 years ago, we build tools"))
        self.assertEqual(set(jobs.boards({"fde": False, "companies": {"ashby": ["Acme"]}})["ashby"]), {"acme"})

    def test_hn_who_is_hiring_thread(self):
        from vidur.scout import apply as apply_mod, hn
        self.settings.data["scout"]["jobs"].update(hn=True, companies={"greenhouse": [], "lever": [], "ashby": []},
                                                   roles=["full stack", "backend", "forward deployed"])
        self.net.on("remotive.com", body={"jobs": []})
        self.net.on("himalayas.app", body={"jobs": []})
        self.net.on("remoteok.com", body=[])
        self.net.on("hn.algolia.com/api/v1/search_by_date", body={"hits": [
            {"objectID": "900", "title": "Ask HN: Who wants to be hired? (January 2027)", "created_at_i": NOW - 9 * DAY},
            {"objectID": "901", "title": "Ask HN: Who is hiring? (January 2027)", "created_at_i": NOW - 9 * DAY}]})
        post = lambda cid, text, days=3: {"id": cid, "author": f"u{cid}", "text": text,   # noqa: E731
                                          "created_at_i": NOW - days * DAY, "children": []}
        self.net.on("hn.algolia.com/api/v1/items/901", body={"id": 901, "children": [
            post(1, "Nimbus | Senior Full Stack Engineer | REMOTE (worldwide) | $120k | https://nimbus.example<p>"
                    "Python, React and AWS. To apply, email jobs [at] nimbus [dot] example with your resume."),
            post(2, "Orbit | Backend Engineer | Remote<p>Python and Django. US only, sorry."),
            post(3, "Quill | Full Stack Developer | ONSITE in Berlin, no remote | Full-time<p>React and node."),
            post(4, "Lumen | Forward Deployed Engineer | Remote<p>Python. Apply: hiring@lumen.example", days=25),
            post(5, "Ask me anything about our stack!"),
            {"id": 6, "author": None, "text": None, "children": []}]})        # a deleted comment
        got = jobs.find(self.settings, NOW, set(), environ={})
        found = {j["company"]: j for j in got["jobs"]}
        self.assertEqual(sorted(found), ["Lumen", "Nimbus"], "Orbit is US only, Quill is on-site in Berlin")
        nimbus, lumen = found["Nimbus"], found["Lumen"]
        self.assertEqual((nimbus["title"], nimbus["place"], nimbus["remote"], nimbus["source"]),
                         ("Senior Full Stack Engineer", "REMOTE (worldwide)", True, "HN Who is hiring"))
        self.assertEqual(nimbus["url"], "https://news.ycombinator.com/item?id=1")
        self.assertEqual(apply_mod.apply_email(nimbus), "jobs@nimbus.example", "a hidden address is made whole")
        self.assertEqual(apply_mod.apply_email(lumen), "hiring@lumen.example")
        self.assertEqual(lumen["roles"], ["forward deployed"], "25 days old: still this month's post")
        self.assertEqual(got["problems"], [])
        self.assertEqual(hn.header("Orbit | Backend Engineer | Remote\nPython. US only, sorry.")["place"],
                         "Remote (US only)")
        self.assertFalse(hn.header("Quill | Full Stack Developer | ONSITE, no remote")["remote"])
        self.assertEqual(hn.header("Halyard – Senior Node.js Software Engineer – 100% Remote"),
                         {"company": "Halyard", "role": "Senior Node.js Software Engineer", "place": "100% Remote",
                          "remote": True}, "dashes instead of bars")
        # last month's thread is not read again
        self.net.on("hn.algolia.com/api/v1/search_by_date", body={"hits": [
            {"objectID": "801", "title": "Ask HN: Who is hiring? (November 2026)", "created_at_i": NOW - 40 * DAY}]})
        self.assertEqual(hn.posts(NOW), [])
        self.assertEqual(len(self.net.urls("items/")), 1)

    def test_a_board_that_is_down_is_named(self):
        self.boards(remotive_status=500)
        text, new = watches.run(self.settings, self.conn, None, None, self.w, NOW)
        self.assertIn("Problems: Remotive: HTTP 500", text)
        self.assertIn("Kite", text)

    def test_without_roles_it_says_what_to_set_and_looks_nowhere(self):
        s = niche_settings()
        text, new = watches.run(s, self.conn, None, None, watches.get(s, self.conn, "jobs"), NOW)
        self.assertIn("tell me first", text)
        self.assertEqual(self.net.calls, [])

    def test_adzuna_only_with_its_keys_and_the_key_never_shows(self):
        self.boards()
        self.net.on("api.adzuna.com", status=401, body="{}")
        got = jobs.find(self.settings, NOW, set(), environ={})
        self.assertEqual(self.net.urls("adzuna"), [])
        got = jobs.find(self.settings, NOW, set(), environ={"ADZUNA_APP_ID": "app1",
                                                            "ADZUNA_APP_KEY": "SECRETadzunaKEY123"})
        self.assertTrue(self.net.urls("adzuna"))
        self.assertTrue(any("Adzuna" in p for p in got["problems"]))
        self.assertNotIn("SECRETadzunaKEY123", jobs.text(got, NOW, self.settings.tz))


class Watches(Base):
    def setUp(self):
        super().setUp()
        self.settings = niche_settings()             # clips 08:00 and news 10:00 are on, jobs is off

    def due(self, at):
        return [w["id"] for w in watches.due(self.settings, self.conn, at)]

    def test_each_watch_once_a_day_at_its_time(self):
        self.assertEqual(self.due(NOW), [])                                  # 06:30
        self.assertEqual(self.due(AT_0810), ["clips"])
        db.set_meta(self.conn, "watch_sent:clips", "2027-01-10")
        self.assertEqual(self.due(AT_0810), [])
        self.assertEqual(self.due(NOW + 5 * 3600), ["news"])                 # 11:30: clips is 3.5 hours late
        self.assertEqual(self.due(AT_0810 + DAY), ["clips"])                 # the next day
        watches.change(self.settings, self.conn, "clips", on=False)
        self.assertEqual(self.due(AT_0810 + DAY), [])

    def test_the_timed_job_sends_the_list_once_and_stays_quiet_when_nothing_is_new(self):
        clip_youtube(self.net)
        fake_groq(self.net, judge)
        seed_niche(self.conn)
        p = pool(self.conn)
        self.assertIn("Clip Scout", watches.timed(self.settings, self.conn, p, None, AT_0810))
        self.assertEqual(watches.timed(self.settings, self.conn, p, None, AT_0810 + 15 * MIN), "")
        searches = len([u for u in self.net.urls("/search")])
        self.assertEqual(watches.timed(self.settings, self.conn, p, None, AT_0810 + DAY), "", "nothing new: quiet")
        self.assertGreater(len(self.net.urls("/search")), searches, "but it did look")
        self.assertEqual(db.get_meta(self.conn, "watch_sent:clips"), "2027-01-11")

    def test_a_command_shows_todays_list_again_or_a_new_one(self):
        self.net.on("hn.algolia.com", body=hn([("Big launch today", 500, NOW - 3600)]))
        self.net.on("news.google.com", body=rss([]))
        first = watches.show(self.settings, self.conn, None, None, "news", NOW)
        calls = len(self.net.calls)
        again = watches.show(self.settings, self.conn, None, None, "news", NOW + 600)
        self.assertEqual(len(self.net.calls), calls, "today's list again, no new look")
        self.assertIn("Big launch today", again)
        self.assertIn("This is today's 06:30 list", again)
        fresh = watches.show(self.settings, self.conn, None, None, "news", NOW + 600, new=True)
        self.assertIn("Nothing new since the last list", fresh)
        self.assertIn("Big launch today", first)

    def test_his_own_keyword_watch(self):
        reply = watches.command(self.settings, self.conn, None, None, "add GTA 6", NOW)
        self.assertIn("Watch W1 created: \"GTA 6\", daily at 09:00", reply)
        w = watches.get(self.settings, self.conn, "W1")
        self.assertTrue(w["on"])
        self.net.on("hn.algolia.com", body=hn([("GTA 6 trailer 3 is out", 20, NOW - 3600)]))
        self.net.on("news.google.com", body=rss([("GTA 6 का नया ट्रेलर", "Aaj Tak", NOW - 1800)]))
        text = watches.command(self.settings, self.conn, None, None, "W1", NOW)
        self.assertIn("Vidur · W1 GTA 6", text)
        self.assertIn("GTA 6 trailer 3 is out", text)
        self.assertIn("GTA 6 का नया ट्रेलर", text)
        self.assertTrue(any(c["query"].get("query") == "GTA 6" for c in self.net.calls))
        self.assertTrue(any(c["query"].get("hl") == "hi" for c in self.net.calls), "Hindi news too")
        self.assertEqual(self.due(NOW + 155 * MIN), ["clips", "W1"])         # 09:05: clips first, W1 next tick
        self.assertIn("Removed: W1", watches.command(self.settings, self.conn, None, None, "drop W1", NOW))
        self.assertIsNone(watches.get(self.settings, self.conn, "W1"))

    def test_changing_a_watch_by_command(self):
        cmd = lambda arg: watches.command(self.settings, self.conn, None, None, arg, NOW)   # noqa: E731
        self.assertIn("clips · Clip Scout · daily at 08:00 · on", cmd(""))
        self.assertIn("is now off", cmd("off clips"))
        self.assertIn("daily at 09:30", cmd("time news 9:30am"))
        self.assertEqual(watches.get(self.settings, self.conn, "news")["time"], "09:30")
        self.assertIn("between 6 AM and 10:45 PM", cmd("time news 11:30pm"))
        self.assertIn("couldn't read that time", cmd("time news soon"))
        self.assertIn("Can't remove 'clips'", cmd("drop clips"))
        self.assertIn("daily at 21:00", cmd("add IPL auction 9pm"))
        self.assertIn("No watch named 'W9'", cmd("W9"))
        self.assertEqual(self.settings.get("scout.clips.on"), True, "the settings file is never changed")

    def test_times_he_might_write(self):
        for text, want in (("9", "09:00"), ("9am", "09:00"), ("9:30 pm", "21:30"), ("21:00", "21:00"),
                           ("12am", "00:00"), ("9 baje", "09:00"), ("25:00", None), ("soon", None)):
            self.assertEqual(watches.parse_time(text), want, text)


class JobRules(Base):
    def test_places_skills_and_roles_written_many_ways(self):
        for place, ok in (("Worldwide", True), ("India", True), ("APAC", True), ("", True), ("Remote", True),
                          ("Remote - US", False), ("USA only", False), ("Europe", False)):
            self.assertEqual(jobs.open_to_india(place), ok, place)
        self.assertEqual(jobs._countries(["Brazil", "India", "Japan"]), "India +2 countries")
        self.assertEqual(jobs._countries([]), "Worldwide")
        self.assertFalse(jobs.open_to_india(jobs._countries(["Indonesia", "Japan", "Peru", "Chile"])))
        tokens = {"node.js", "nextjs", "python", "react"}
        self.assertTrue(jobs.has_skill("Node.js", tokens, ""))
        self.assertTrue(jobs.has_skill("next.js", tokens, ""))
        self.assertFalse(jobs.has_skill("express", tokens, ""))
        self.assertTrue(jobs.has_skill("github actions", set(), "we use github actions daily"))
        cfg = {"roles": ["full stack", "backend"], "skills": [], "places": ["remote"], "skip_titles": ["staff"]}
        job = {"title": "", "text": "", "place": "Worldwide", "remote": True, "at": NOW, "key": "x"}
        for title, ok in (("Full-Stack Engineer", True), ("Fullstack Developer", True), ("Back-end Engineer", True),
                          ("Staff Backend Engineer", False), ("Designer", False)):
            self.assertEqual(bool(jobs.match({**job, "title": title}, cfg, NOW)), ok, title)

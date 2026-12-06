"""LinkedIn's own analytics file (Vidur 1.7.0): read with the standard library, matched to Vidur's posted drafts."""
import datetime as dt
import json
import os
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from vidur.publish import drafts, linkedin_file

from .helpers import DAY, NOW, Base, niche_settings

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def col(k: int) -> str:
    out = ""
    k += 1
    while k:
        k, r = divmod(k - 1, 26)
        out = chr(65 + r) + out
    return out


def write_xlsx(path: Path, book: dict) -> Path:
    """A real .xlsx: shared strings for text in even columns, inline text in odd ones, numbers as numbers."""
    shared: list[str] = []
    sheets = []
    for rows in book.values():
        xml_rows = []
        for i, row in enumerate(rows, 1):
            cells = []
            for k, v in enumerate(row):
                ref = f"{col(k)}{i}"
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    cells.append(f'<c r="{ref}"><v>{v}</v></c>')
                elif k % 2 == 0:
                    shared.append(str(v))
                    cells.append(f'<c r="{ref}" t="s"><v>{len(shared) - 1}</v></c>')
                else:
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>')
            xml_rows.append(f'<row r="{i}">{"".join(cells)}</row>')
        sheets.append(f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(xml_rows)}</sheetData></worksheet>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{rel}"><sheets>' + "".join(
            f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>' for n, name in enumerate(book, 1))
            + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                       f'<Relationship Id="rId{n}" Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(book) + 1))
                   + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">' + "".join(
            f"<si><t>{escape(s)}</t></si>" for s in shared) + "</sst>")
        for n, xml in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{n}.xml", xml)
    return path


def us(day: dt.date) -> str:
    return f"{day.month}/{day.day}/{day.year}"


def serial(day: dt.date) -> int:
    return (day - dt.date(1899, 12, 30)).days


FEED = "https://www.linkedin.com/feed/update/"


class LinkedInFile(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        root = Path(tempfile.mkdtemp())
        self.home = root / "vidur"
        self.docs = root / "cache" / "documents"
        self.docs.mkdir(parents=True)
        self.ids = {}
        for name, days, urn in (("a", 5, "urn:li:share:7111"), ("b", 3, "urn:li:share:7222"),
                                ("c", 2, "urn:li:share:7333")):
            did = drafts.add(self.conn, f"Post {name} first line\nmore", made_by="vidur", target="linkedin",
                             source="Work log, Vidur: x")
            self.conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, post_ref = ? WHERE id = ?",
                              (NOW - days * DAY, f"{FEED}{urn}/", did))
            self.ids[name] = did
        self.conn.commit()
        self.day = {n: dt.datetime.fromtimestamp(NOW - d * DAY, self.s.tz).date() for n, d in
                    (("a", 5), ("b", 3), ("c", 2), ("own", 8))}

    def top_posts(self) -> Path:
        d = self.day
        return write_xlsx(self.docs / "Content_2027-01-10.xlsx", {
            "DISCOVERY": [["Overall Performance", "1/1/2027 - 1/10/2027"], ["Impressions", 5400]],
            "ENGAGEMENT": [["Date", "Impressions", "Engagements"], [us(d["a"]), 900, 30]],
            "TOP POSTS": [
                ["Maximum of 50 posts available to include in this list"], [],
                ["Post URL", "Post publish date", "Engagements", None, "Post URL", "Post publish date", "Impressions"],
                [f"{FEED}urn:li:activity:9999", us(d["b"]), 41, None, f"{FEED}urn:li:share:7111", us(d["a"]), "1,250"],
                [f"{FEED}urn:li:share:7111", us(d["a"]), 30, None, f"{FEED}urn:li:activity:9999", serial(d["b"]), 800],
                [f"{FEED}urn:li:activity:8881", us(d["c"]), 5, None, f"{FEED}urn:li:activity:8882", us(d["c"]), 300],
                [f"{FEED}urn:li:activity:7777", us(d["own"]), 9, None, f"{FEED}urn:li:activity:8881", us(d["c"]), 200]],
            "FOLLOWERS": [["Total followers on 1/10/2027:", 812]]})

    def results(self, name):
        raw = self.conn.execute("SELECT results FROM drafts WHERE id = ?", (self.ids[name],)).fetchone()[0]
        return json.loads(raw) if raw else None

    def test_top_posts_are_matched_by_link_or_by_day(self):
        text = linkedin_file.import_file(self.s, self.conn, self.top_posts(), now=NOW)
        a, b = self.results("a"), self.results("b")
        self.assertEqual((a["views"], a["engagements"], a["from"]), (1250, 30, "LinkedIn file"), "same number in the link")
        self.assertEqual((b["views"], b["engagements"]), (800, 41), "a different number, so by its day")
        self.assertIsNone(self.results("c"), "two rows on its day: not guessed")
        self.assertIn("5 posts in the file; 2 matched to Vidur's posts.", text)
        self.assertIn(f"• #{self.ids['a']} ({self.day['a']:%d %b}): 1,250 views, 30 engagements", text)
        self.assertIn("Not matched: 3 (posts you wrote yourself, or two posts on one day).", text)
        self.assertIn("LinkedIn: numbers for 2 of your posts.", text)

    def test_a_one_post_file_keeps_what_was_there(self):
        drafts.record_result(self.conn, self.ids["a"], "4 reposts", now=NOW)
        path = write_xlsx(self.docs / "post.xlsx", {"PERFORMANCE": [
            ["Post URL", f"{FEED}urn:li:share:7111/"], ["Post Date", us(self.day["a"])], ["Impressions", "1,500"],
            ["Members reached", 1100], ["Reactions", 40], ["Comments", 5], ["Engagement rate", "3.2%"]]})
        linkedin_file.import_file(self.s, self.conn, path, now=NOW)
        a = self.results("a")
        self.assertEqual({k: a[k] for k in ("views", "reached", "likes", "comments", "reposts")},
                         {"views": 1500, "reached": 1100, "likes": 40, "comments": 5, "reposts": 4})
        self.assertNotIn("engagements", a, "a rate is not a count")

    def test_only_its_folders_and_the_newest_file(self):
        self.assertIn("Send me LinkedIn's analytics file first", linkedin_file.command(self.s, self.conn, self.home, NOW))
        path = self.top_posts()
        self.assertEqual(linkedin_file.allowed(str(path), self.home), path.resolve())
        outside = write_xlsx(Path(tempfile.mkdtemp()) / "x.xlsx", {"S": [["Post URL"]]})
        self.assertIsNone(linkedin_file.allowed(str(outside), self.home), "a file anywhere else is not read")
        self.assertIsNone(linkedin_file.allowed(str(self.docs / ".." / ".." / "vidur.db"), self.home))
        (self.home / "inbox").mkdir(parents=True)
        later = write_xlsx(self.home / "inbox" / "later.xlsx", {"S": [["nothing"]]})
        os.utime(path, (NOW - 3600, NOW - 3600))
        os.utime(later, (NOW, NOW))
        self.assertIn("no post table in that file", linkedin_file.command(self.s, self.conn, self.home, NOW))
        os.utime(later, (NOW - 9 * DAY, NOW - 9 * DAY))
        self.assertIn("2 matched", linkedin_file.command(self.s, self.conn, self.home, NOW), "older than a week: left")
        bad = self.docs / "bad.xlsx"
        bad.write_bytes(b"not a zip")
        self.assertIn("this is not an Excel (.xlsx) file", linkedin_file.import_file(self.s, self.conn, bad, NOW))

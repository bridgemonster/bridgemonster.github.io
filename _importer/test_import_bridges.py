"""Offline tests. Run: python3 -m unittest discover _importer"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import import_bridges as ib

KF124 = """Footbridge KF124 spans Salisbury Road (梳士巴利道) in Tsim Sha Tsui (尖沙咀), directly linking the Garden of Stars.

Photo by: Dr Matthew Chuo; Oct 2026

#StructuralEngineering #Footbridge"""
LINHAI = """Some structural detailing of the Qianhai Linhai-Guiwan River Bridge (前海合作区临海桂湾河桥) in Shenzhen (深圳).

Photo by: Dr Matthew Chuo; Oct 2026 

#BridgeEngineering #SteelBridge"""
TINGHAI = """Tinghai Guiwanhe Bridge (听海桂湾河桥), Shenzhen, China.

Photo by: Dr Matthew Chuo; Oct 2026.

#roadbridge #infrastructure"""


def post(caption, platform="instagram", key="abc", day="2026-10-14"):
    return {"key": f"{platform}:{key}", "platform": platform, "url": f"https://example.org/p/{key}/",
            "time": day + "T08:00:00+0000", "caption": caption, "photos": []}


class Captions(unittest.TestCase):
    def check(self, caption, **expected):
        info = ib.parse_caption(caption)
        self.assertEqual({k: info[k] for k in expected}, expected)

    def test_real_captions(self):
        self.check(KF124, name="Footbridge KF124", native=None, place="Tsim Sha Tsui", type="footbridge",
                   credit="Dr Matthew Chuo; Oct 2026", tags=["StructuralEngineering", "Footbridge"])
        self.check(LINHAI, name="Qianhai Linhai-Guiwan River Bridge", native="前海合作区临海桂湾河桥", place="Shenzhen")
        self.check(TINGHAI, name="Tinghai Guiwanhe Bridge", native="听海桂湾河桥", place="Shenzhen, China",
                   type="road bridge", credit="Dr Matthew Chuo; Oct 2026")

    def test_pin_line_wins(self):
        self.check("A lovely walk.\n📍 Tower Bridge, London, UK", name="Tower Bridge", place="London, UK")
        self.check("Tower Bridge at night\n📍 London, UK", name="Tower Bridge", place="London, UK")

    def test_credit_line_with_coordinates(self):
        self.check("Temburong Bridge, the longest in Southeast Asia.\n📷 Ida Phang (@ida) | 📅 Feb 2025 | 📍 4.8862, 115.08350",
                   credit="Ida Phang", point=(4.8862, 115.0835))
        self.check("WGS 84 coordinates: 4.34074, 113.99257\n📸 📅 Photo credit: Minsar Sdn. Bhd.", point=(4.34074, 113.99257),
                   credit="Minsar Sdn. Bhd")
        self.check("Tower Bridge opens! 📸\n📸 Tagging: @someone", credit=None, point=None)

    def test_month_is_not_a_place(self):
        self.check("Tower Bridge seen in October 2026 in London", place="London")

    def test_no_bridge(self):
        self.check("Happy new year! More soon.", name=None, place=None, title="Happy new year")

    def test_body_keeps_text_only(self):
        text = ib.parse_caption(KF124)["text"]
        self.assertTrue(text.startswith("Footbridge KF124 spans"))
        self.assertNotIn("#", text)
        self.assertNotIn("Photo by", text)

    def test_markup_is_inert(self):
        out = ib.caption_markdown("{{ site }} {% raw %} <script> *x* [a](b)\n- item")
        for bad in ("{{", "{%", "<script>", " *x*", "\n- item"):
            self.assertNotIn(bad, out)


class Importing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name, value in {"geocode": None, "find_on_wikidata": None, "similar_bridges": []}.items():
            patch = mock.patch.object(ib, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def files(self):
        return [p.name for p in ib.post_files(self.root)]

    def test_runs_once(self):
        self.assertEqual(len(ib.run([post(TINGHAI)], self.root, 10)), 1)
        self.assertEqual(ib.run([post(TINGHAI)], self.root, 10), [])
        self.assertEqual(self.files(), ["2026-10-14-tinghai-guiwanhe-bridge.md"])

    def test_deleted_post_stays_deleted(self):
        ib.run([post(TINGHAI)], self.root, 10)
        ib.post_files(self.root)[0].unlink()
        ib.run([post(TINGHAI)], self.root, 10)
        self.assertEqual(self.files(), [])

    def test_cross_post_adds_a_link(self):
        ib.run([post(TINGHAI), post(TINGHAI, "facebook", "xyz", "2026-10-15")], self.root, 10)
        self.assertEqual(len(self.files()), 1)
        text = ib.post_files(self.root)[0].read_text()
        self.assertIn('"platform": "facebook"', text)
        self.assertIn('"platform": "instagram"', text)

    def test_cross_post_is_found_after_a_new_title(self):
        ib.run([post(TINGHAI, "facebook", "xyz")], self.root, 10)
        old = ib.post_files(self.root)[0]
        old.rename(old.with_name("2026-10-14-a-better-title.md"))
        ib.run([post(TINGHAI)], self.root, 10)
        self.assertEqual(self.files(), ["2026-10-14-a-better-title.md"])

    def test_caption_coordinates_win(self):
        with mock.patch.object(ib, "fetch", return_value={"lat": "1.5", "lon": "110.3", "address": {"city": "Kuching", "country": "Malaysia", "country_code": "my"}}):
            ib.run([post(TINGHAI + "\n📍 1.5543, 110.3247")], self.root, 10)
        text = ib.post_files(self.root)[0].read_text()
        for line in ('place: "Kuching, Malaysia"', "lat: 1.5543", "approximate: false"):
            self.assertIn(line, text)

    def test_second_post_of_a_bridge_is_its_own_entry(self):
        ib.run([post(TINGHAI, key="one"), post(TINGHAI, key="two")], self.root, 10)
        self.assertEqual(len(self.files()), 2)

    def test_same_bridge_on_another_day_gets_its_own_address(self):
        ib.run([post(TINGHAI, key="one"), post(TINGHAI, key="two", day="2026-12-01")], self.root, 10)
        self.assertEqual(self.files(), ["2026-10-14-tinghai-guiwanhe-bridge.md", "2026-12-01-tinghai-guiwanhe-bridge-2.md"])

    def test_backlog_is_limited_oldest_first(self):
        ib.run([post(LINHAI, key="new", day="2026-10-15"), post(TINGHAI, key="old")], self.root, 1)
        self.assertEqual(self.files(), ["2026-10-14-tinghai-guiwanhe-bridge.md"])

    def test_photos_are_added_to_a_post_written_by_hand(self):
        ib.run([post(TINGHAI)], self.root, 10)
        (self.root / ib.SEEN_FILE).unlink()
        with mock.patch.object(ib, "save_photos", return_value=["/images/bridges/x.jpg"]):
            ib.run([{**post(TINGHAI), "photos": ["https://example.org/x.jpg"]}], self.root, 10)
        self.assertEqual(len(self.files()), 1)
        self.assertIn('photos:\n  - "/images/bridges/x.jpg"', ib.post_files(self.root)[0].read_text())

    def test_lookup_failure_keeps_the_post(self):
        with mock.patch.object(ib, "locate", side_effect=RuntimeError("busy")):
            report = ib.run([post(TINGHAI)], self.root, 10)
        self.assertIn("lookup failed", report[0])
        self.assertEqual(len(self.files()), 1)

    def test_one_bad_post_does_not_lose_the_rest(self):
        good, bad = post(TINGHAI), post(LINHAI, key="bad", day="2026-10-13")
        real = ib.import_post
        with mock.patch.object(ib, "import_post", side_effect=lambda p, r: 1 / 0 if p is bad else real(p, r)):
            report = ib.run([good, bad], self.root, 10)
        self.assertIn("Skipped", report[0])
        self.assertEqual(self.files(), ["2026-10-14-tinghai-guiwanhe-bridge.md"])
        self.assertEqual(json.loads((self.root / ib.SEEN_FILE).read_text()), [good["key"]])


class Api(unittest.TestCase):
    def test_error_inside_a_normal_reply_is_retried(self):
        def replies(*bodies):
            return mock.patch.object(ib.urllib.request, "urlopen", side_effect=[io.BytesIO(b) for b in bodies])
        busy = b'{"error": {"code": "busy"}}'
        with mock.patch.object(ib.time, "sleep"):
            with replies(busy, b'{"search": []}'):
                self.assertEqual(ib.fetch("https://example.org/"), {"search": []})
            with replies(busy, busy, busy, busy), self.assertRaisesRegex(RuntimeError, "busy"):
                ib.fetch("https://example.org/")

    def test_instagram_album_video_and_paging(self):
        pages = [
            {"instagram_business_account": {"id": "9"}},
            {"data": [{"id": "1", "permalink": "https://www.instagram.com/p/AAA/", "timestamp": "2026-10-14T08:00:00+0000",
                       "media_type": "CAROUSEL_ALBUM", "children": {"data": [
                           {"media_type": "IMAGE", "media_url": "i"},
                           {"media_type": "VIDEO", "media_url": "v", "thumbnail_url": "t"}]}}],
             "paging": {"next": "x", "cursors": {"after": "c"}}},
            {"data": [{"id": "2", "permalink": "https://www.instagram.com/reel/B-B/", "timestamp": "2026-10-15T08:00:00+0000",
                       "media_type": "IMAGE", "media_url": "j"}]},
        ]
        with mock.patch.object(ib, "fetch", side_effect=pages):
            posts = list(ib.instagram_posts("5", "token"))
        self.assertEqual([p["key"] for p in posts], ["instagram:AAA", "instagram:B-B"])
        self.assertEqual([p["photos"] for p in posts], [["i", "t"], ["j"]])

    def test_personal_instagram_account_is_skipped(self):
        with mock.patch.object(ib, "fetch", return_value={"id": "5"}):
            self.assertEqual(list(ib.instagram_posts("5", "token")), [])

    def test_facebook_works_without_instagram_permission(self):
        with mock.patch.object(ib, "facebook_posts", return_value=iter([{"key": "facebook:1"}])), \
                mock.patch.object(ib, "fetch", side_effect=RuntimeError("answered 400: permission")):
            self.assertEqual(ib.all_posts("5", "token"), [{"key": "facebook:1"}])

    def test_facebook(self):
        page = {"data": [
            {"id": "5_1", "message": "Hi", "created_time": "2026-10-14T08:00:00+0000", "permalink_url": "u",
             "full_picture": "full", "attachments": {"data": [{"media": {"image": {"src": "one"}}}]}},
            {"id": "5_2", "created_time": "2026-10-14T08:00:00+0000", "permalink_url": "u"}]}
        with mock.patch.object(ib, "fetch", return_value=page):
            posts = list(ib.facebook_posts("5", "token"))
        self.assertEqual([(p["key"], p["photos"]) for p in posts], [("facebook:5_1", ["one"])])


if __name__ == "__main__":
    unittest.main()

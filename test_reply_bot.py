import unittest
import reply_bot as b


class Trigger(unittest.TestCase):
    def test_yes(self):
        for t in ["ژاپۆن", "ژاپون", "ژاپۆن 🇯🇵", "بنووسە ژاپۆن", "«ژاپۆن»", "ژاپۆن!", " ژاپۆن\n",
                  "سڵاو ژاپۆن", "ژاپوٚن", "ژاپۆن ژاپۆن", "ژاپ‌ۆن"[:0] + "ژاپۆن."]:
            self.assertTrue(b.is_trigger(t), t)

    def test_no(self):
        for t in ["ژاپۆنی", "فێربوونی ژاپۆنی زۆر خۆشە", "ژاپۆنیا", "japan", "ژاپ", "", None,
                  "سوپاس مامۆستا", "زمانی ژاپۆنیی"]:
            self.assertFalse(b.is_trigger(t), t)


class Replies(unittest.TestCase):
    def test_link_and_stable(self):
        a = b.pick_reply("abc", "https://x.y/c.png")
        self.assertIn("https://x.y/c.png", a)
        self.assertEqual(a, b.pick_reply("abc", "https://x.y/c.png"))
        self.assertNotIn("{link}", a)

    def test_all_variants_used(self):
        seen = {b.pick_reply(f"id{i}", "https://l") for i in range(60)}
        self.assertEqual(len(seen), len(b.REPLIES))

    def test_no_price(self):
        for r in b.REPLIES:
            self.assertNotIn("دینار", r)
            self.assertLess(len(r), 400)


class OurReply(unittest.TestCase):
    def test_shown_reply(self):
        th = {"id": "t", "snippet": {"totalReplyCount": 1},
              "replies": {"comments": [{"snippet": {"authorChannelId": {"value": "ME"}}}]}}
        self.assertTrue(b.thread_has_our_reply(None, th, "ME"))

    def test_other_reply(self):
        th = {"id": "t", "snippet": {"totalReplyCount": 1},
              "replies": {"comments": [{"snippet": {"authorChannelId": {"value": "X"}}}]}}
        self.assertFalse(b.thread_has_our_reply(None, th, "ME"))

    def test_no_replies(self):
        self.assertFalse(b.thread_has_our_reply(None, {"id": "t", "snippet": {"totalReplyCount": 0}}, "ME"))

    def test_hidden_replies_are_fetched(self):
        calls = []
        def fake_get(tok, path, **p):
            calls.append(p)
            return {"items": [{"snippet": {"authorChannelId": {"value": "ME"}}}]}
        old = b.get; b.get = fake_get
        try:
            th = {"id": "t", "snippet": {"totalReplyCount": 9},
                  "replies": {"comments": [{"snippet": {"authorChannelId": {"value": "X"}}}]}}
            self.assertTrue(b.thread_has_our_reply(None, th, "ME"))
            self.assertEqual(calls[0]["parentId"], "t")
        finally:
            b.get = old


class FullRun(unittest.TestCase):
    def test_main_flow(self):
        import os, time as _t
        now = _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime())
        old = _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(_t.time() - 60 * 86400))
        def th(i, text, author="U", replies=None, ts=now):
            r = replies or []
            return {"id": i, "snippet": {"videoId": "v", "totalReplyCount": len(r), "topLevelComment": {"snippet": {
                "textOriginal": text, "authorChannelId": {"value": author}, "authorDisplayName": i, "publishedAt": ts}}},
                "replies": {"comments": [{"snippet": {"authorChannelId": {"value": a}}} for a in r]}}
        threads = [th("A", "ژاپۆن"), th("B", "ژاپۆن", author="ME"), th("C", "ژاپۆن", replies=["ME"]),
                   th("D", "زۆر جوانە"), th("E", "ژاپون 🇯🇵", replies=["X"]), th("F", "ژاپۆن", ts=old)]
        posted = []
        def fake_http(method, url, data=None, headers=None):
            if "oauth2" in url: return {"access_token": "t"}
            if method == "POST": posted.append(data["snippet"]); return {}
            raise AssertionError(url)
        def fake_get(tok, path, **p):
            if path == "channels": return {"items": [{"id": "ME", "snippet": {"title": "Mido"}}]}
            if path == "commentThreads": return {"items": threads}
            raise AssertionError(path)
        b._http, b.get = fake_http, fake_get
        os.environ.update(YT_CLIENT_ID="x", YT_CLIENT_SECRET="x", YT_REFRESH_TOKEN="x", GIFT_URL="https://g/c.png", DRY_RUN="0")
        b.main()
        self.assertEqual([p["parentId"] for p in posted], ["A", "E"])
        self.assertTrue(all("https://g/c.png" in p["textOriginal"] for p in posted))
        posted.clear(); os.environ["DRY_RUN"] = "1"; b.main()
        self.assertEqual(posted, [])


if __name__ == "__main__":
    unittest.main()

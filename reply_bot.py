"""YouTube auto-reply for the «ژاپۆن» gift comment.

No AI: it only sends one of the fixed, owner-approved texts in REPLIES.
Rules:
  - only top-level comments on our own channel's videos
  - only when the comment contains the word ژاپۆن (or a spelling variant) as a whole word
  - never on our own comments
  - never twice in one thread (checks every reply in the thread for our channel first)
  - at most MAX_PER_RUN replies per run
Env: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, GIFT_URL; DRY_RUN=1 to only print.
Stdlib only.
"""
import json
import os
import re
import sys
import time
import hashlib
import calendar
import urllib.parse
import urllib.request
import urllib.error

API = "https://www.googleapis.com/youtube/v3"
MAX_PER_RUN = 20
MAX_AGE_DAYS = 30

# Fixed texts, approved by the owner. {link} = the gift chart.
REPLIES = [
    "سوپاس بۆ کۆمێنتەکەت 🙏 ئەمە دیارییەکەتە، خشتەی هیراگانا بە خۆڕایی:\n{link}\nهەموو پیتەکان بە کوردی و هەنگاو بە هەنگاو لە کتێبی «لە کوردستانەوە بۆ تۆکیۆ» ڕوون کراونەتەوە 📕",
    "بەخێربێیت بۆ فێربوونی ژاپۆنی 🇯🇵 خشتەی هیراگاناکەت لێرەیە، بە خۆڕایی:\n{link}\nپێشنیار: ڕۆژانە ٥ پیت فێربە، لە ماوەی ١٠ ڕۆژدا هەر ٤٦ پیتەکە دەزانیت.",
    "دەستخۆش 👏 ئەمە دیارییەکەتە، خشتەی هیراگانا:\n{link}\nئەگەر دەتەوێت کتێبی «لە کوردستانەوە بۆ تۆکیۆ» ببینیت، لە Instagram نامەمان بۆ بنێرە: @mhamad_jp",
]

# Normalise Arabic-script variants so ژاپون / ژاپۆن / ژاپوٚن all match.
_NORM = str.maketrans({
    "ك": "ک", "ي": "ی", "ى": "ی", "ۆ": "و", "ؤ": "و", "ٚ": None,
    "‌": None, "‍": None, "‎": None, "‏": None, "ـ": None,
})
# a "letter" that may not touch the keyword on either side (so ژاپۆنی / ژاپۆنیا do NOT match)
_LETTER = r"[\w؀-ۿ]"
_KEY = re.compile(r"(?<!" + _LETTER + r")ژاپون(?!" + _LETTER + r")")


def is_trigger(text: str) -> bool:
    t = (text or "").translate(_NORM)
    return bool(_KEY.search(t))


def pick_reply(comment_id: str, link: str) -> str:
    i = int(hashlib.sha256(comment_id.encode()).hexdigest(), 16) % len(REPLIES)
    return REPLIES[i].format(link=link)


def _http(method, url, data=None, headers=None):
    body = None
    headers = dict(headers or {})
    if data is not None:
        if headers.get("Content-Type") == "application/json":
            body = json.dumps(data).encode()
        else:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if e.code >= 500 and attempt < 2:
                time.sleep(5)
                continue
            raise RuntimeError(f"HTTP {e.code} {url.split('?')[0]}: {msg[:400]}")


def access_token():
    r = _http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    })
    return r["access_token"]


def get(tok, path, **params):
    return _http("GET", f"{API}/{path}?{urllib.parse.urlencode(params)}",
                 headers={"Authorization": f"Bearer {tok}"})


def thread_has_our_reply(tok, thread, channel_id):
    total = thread["snippet"].get("totalReplyCount", 0)
    if total == 0:
        return False
    shown = thread.get("replies", {}).get("comments", [])
    if any(c["snippet"].get("authorChannelId", {}).get("value") == channel_id for c in shown):
        return True
    if total <= len(shown):
        return False
    page = None
    while True:  # thread has more replies than the list shows: read them all
        p = {"part": "snippet", "parentId": thread["id"], "maxResults": 100, "textFormat": "plainText"}
        if page:
            p["pageToken"] = page
        r = get(tok, "comments", **p)
        if any(c["snippet"].get("authorChannelId", {}).get("value") == channel_id for c in r.get("items", [])):
            return True
        page = r.get("nextPageToken")
        if not page:
            return False


def recent_threads(tok, channel_id):
    cutoff = time.time() - MAX_AGE_DAYS * 86400
    page = None
    for _ in range(5):  # up to 500 newest threads
        p = {"part": "snippet,replies", "allThreadsRelatedToChannelId": channel_id,
             "maxResults": 100, "order": "time", "textFormat": "plainText"}
        if page:
            p["pageToken"] = page
        r = get(tok, "commentThreads", **p)
        for th in r.get("items", []):
            ts = th["snippet"]["topLevelComment"]["snippet"]["publishedAt"]
            if calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) < cutoff:
                return
            yield th
        page = r.get("nextPageToken")
        if not page:
            return


def main():
    dry = os.environ.get("DRY_RUN") == "1"
    link = os.environ.get("GIFT_URL", "").strip()
    if not link.startswith("https://"):
        sys.exit("GIFT_URL missing or not https")
    tok = access_token()
    me = get(tok, "channels", part="id,snippet", mine="true")["items"][0]
    channel_id = me["id"]
    print(f"channel: {me['snippet']['title']} ({channel_id}) dry_run={dry}")
    sent = checked = 0
    for th in recent_threads(tok, channel_id):
        top = th["snippet"]["topLevelComment"]["snippet"]
        checked += 1
        if top.get("authorChannelId", {}).get("value") == channel_id:
            continue
        if not is_trigger(top.get("textOriginal") or top.get("textDisplay", "")):
            continue
        if thread_has_our_reply(tok, th, channel_id):
            continue
        text = pick_reply(th["id"], link)
        who = top.get("authorDisplayName", "?")
        print(f"REPLY -> {who} on video {th['snippet'].get('videoId')} thread {th['id']}")
        if not dry:
            _http("POST", f"{API}/comments?part=snippet",
                  {"snippet": {"parentId": th["id"], "textOriginal": text}},
                  headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        sent += 1
        if sent >= MAX_PER_RUN:
            break
    print(f"checked {checked} threads, replied {sent}{' (dry run)' if dry else ''}")


if __name__ == "__main__":
    main()

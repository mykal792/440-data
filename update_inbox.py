#!/usr/bin/env python3
"""
update_inbox.py - hands Claude's weekly update drafts to the commissioner's inbox on the site.

Stand-alone, run by hand / by the weekly-update scheduled task (never by a workflow).
The site's inbox lives in Supabase (440andfriends migration 066: update_drafts). Claude reaches it
with INBOX_BOT_KEY (an environment secret; the commish makes the key in Settings > Commissioner >
Inbox, only its hash is in the database). The key can drop drafts and read the ones sent back.
It can't publish: only the commish's Publish button puts an update on the site.

    python3 update_inbox.py put docs/updates/drafts/week15-update.html --week 15 --title "Week 15 Update" --note "What I wrote / changed"
    python3 update_inbox.py waiting             # drafts sent back with notes + published ones Claude hasn't learned from yet
    python3 update_inbox.py waiting --html DIR  # same, and writes each draft's current page to DIR/<id>.html
    python3 update_inbox.py done <id>           # finished with a published draft: it stops showing up in waiting
    python3 update_inbox.py recent --html DIR   # the last 3 published updates from the site (--n for more), saved to DIR
    python3 update_inbox.py style               # print the style notes (what Claude has learned; the commish can edit them)
    python3 update_inbox.py style-set FILE      # replace the style notes with FILE's text

Uses the site's PUBLIC publishable key (same as pull_overrides.py) plus the bot key.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc

SUPABASE_URL = "https://aeftwauvssvbiqpxnkdc.supabase.co"
PUBLISHABLE_KEY = "sb_publishable_fC9n-WiA8gLwxaOEPH7WKA_sAj8FDQx"


def rpc(name, args):
    key = os.environ.get("INBOX_BOT_KEY", "").strip()
    if not key:
        sys.exit("INBOX_BOT_KEY isn't set. The commish makes it in Settings > Commissioner > Inbox > Claude's key, "
                 "then adds it to the Claude environment's secrets.")
    body = json.dumps(dict(args, k=key)).encode()
    req = urllib.request.Request("%s/rest/v1/rpc/%s" % (SUPABASE_URL, name), data=body, method="POST", headers={
        "apikey": PUBLISHABLE_KEY, "Authorization": "Bearer " + PUBLISHABLE_KEY,
        "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as e:
        sys.exit("%s failed (%s): %s" % (name, e.code, e.read().decode()[:400]))


def published(n):
    """The newest n weekly updates on the site (public). Leaves out the old Wix imports (their body is only a link)."""
    url = ("%s/rest/v1/posts?kind=eq.update&legacy=is.false&private=is.false&week=gt.0"
           "&select=season,week,title,created_at,body_html&order=created_at.desc&limit=%d" % (SUPABASE_URL, n))
    req = urllib.request.Request(url, headers={"apikey": PUBLISHABLE_KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit("Reading updates failed (%s): %s" % (e.code, e.read().decode()[:400]))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("put")
    p.add_argument("file")
    p.add_argument("--week", type=int, required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--note", default=None, help="short note to the commish: what's in it / what changed")
    p.add_argument("--season", type=int, default=yc.SEASON)
    w = sub.add_parser("waiting")
    w.add_argument("--html", default=None)
    x = sub.add_parser("done")
    x.add_argument("id", type=int)
    r = sub.add_parser("recent")
    r.add_argument("--n", type=int, default=3)
    r.add_argument("--html", required=True)
    sub.add_parser("style")
    ss = sub.add_parser("style-set")
    ss.add_argument("file")
    a = ap.parse_args()

    if a.cmd == "put":
        html = Path(a.file).read_text(encoding="utf-8")
        did = rpc("bot_draft_put", {"p_season": a.season, "p_week": a.week, "p_title": a.title, "p_html": html, "p_reply": a.note})
        print("In the inbox: draft %s (%s, %d KB)" % (did, a.title, len(html) // 1024))
    elif a.cmd == "waiting":
        rows = rpc("bot_drafts", {}) or []
        if a.html:
            Path(a.html).mkdir(parents=True, exist_ok=True)
        for r in rows:
            if a.html:
                Path(a.html, "%d.html" % r["id"]).write_text(r["html"], encoding="utf-8")
                if r.get("bot_html"):   # Claude's own last version, to compare with what he kept
                    Path(a.html, "%d.bot.html" % r["id"]).write_text(r["bot_html"], encoding="utf-8")
            r = {k: v for k, v in r.items() if k not in ("html", "bot_html")}
            print(json.dumps(r))
        if not rows:
            print("Nothing waiting.")
    elif a.cmd == "recent":
        out = Path(a.html)
        out.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(published(a.n), 1):
            f = out / ("%02d-%s-week%s.html" % (i, p["season"], p["week"]))
            f.write_text(p["body_html"] or "", encoding="utf-8")
            print("%s  %s  %s" % (f, p["created_at"][:10], p["title"]))
    elif a.cmd == "style":
        print(rpc("bot_style", {}) or "(no notes yet)")
    elif a.cmd == "style-set":
        rpc("bot_style_set", {"p_notes": Path(a.file).read_text(encoding="utf-8").strip()})
        print("Style notes saved.")
    else:
        # bot_drafts lists a published draft until its wix_url is set. There are no Wix copies any more (owner,
        # Dec 2026), so an empty one means "done" (and the inbox shows no Wix button for it).
        rpc("bot_draft_wix", {"p_id": a.id, "p_url": ""})
        print("Draft %d is done." % a.id)


if __name__ == "__main__":
    main()

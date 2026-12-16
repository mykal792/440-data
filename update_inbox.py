#!/usr/bin/env python3
"""
update_inbox.py - hands Claude's weekly update drafts to the commissioner's inbox on the site.

Stand-alone, run by hand / by the weekly-update scheduled task (never by a workflow).
The site's inbox lives in Supabase (440andfriends migration 066: update_drafts). Claude reaches it
with INBOX_BOT_KEY (an environment secret; the commish makes the key in Settings > Commissioner >
Inbox, only its hash is in the database). The key can drop drafts and read the ones sent back.
It can't publish: only the commish's Publish button puts an update on the site.

    python3 update_inbox.py put docs/updates/drafts/week15-update.html --week 15 --title "Week 15 Update" --note "What I wrote / changed"
    python3 update_inbox.py waiting             # drafts sent back with notes + published ones not yet copied for Wix
    python3 update_inbox.py waiting --html DIR  # same, and writes each draft's current page to DIR/<id>.html
    python3 update_inbox.py wix <id> <url>      # tell the inbox where the Wix copy is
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
    x = sub.add_parser("wix")
    x.add_argument("id", type=int)
    x.add_argument("url")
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
    elif a.cmd == "style":
        print(rpc("bot_style", {}) or "(no notes yet)")
    elif a.cmd == "style-set":
        rpc("bot_style_set", {"p_notes": Path(a.file).read_text(encoding="utf-8").strip()})
        print("Style notes saved.")
    else:
        rpc("bot_draft_wix", {"p_id": a.id, "p_url": a.url})
        print("Saved the Wix link on draft %d." % a.id)


if __name__ == "__main__":
    main()

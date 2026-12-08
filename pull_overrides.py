#!/usr/bin/env python3
"""
pull_overrides.py - the commissioner's Dot Pot fixes, from the website.

The commish changes a settled dot on the site (Settings > Commissioner > Dot Pot).
The site saves it in Supabase (table dot_overrides, 440andfriends migration 024).
This copies those rows into dot-overrides.json, which yahoo_common.load_ledger()
lays over bank-ledger.json, so the Dot Pot (pull_dots.py) and the bank column
(pull_standings.py) both pay the right person. Runs before them in the workflows.

Reads with the site's PUBLIC publishable key (the same one in the website's
supabase-config.js): everyone may read the fixes, only the commish can write them,
enforced by the database. No secret needed.

If Supabase can't be reached the old file is kept as it is (never emptied by a
hiccup). The file is only rewritten when the fixes actually changed.

    python3 pull_overrides.py
    python3 pull_overrides.py --dry-run
"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yahoo_common as yc

SUPABASE_URL = "https://aeftwauvssvbiqpxnkdc.supabase.co"
PUBLISHABLE_KEY = "sb_publishable_fC9n-WiA8gLwxaOEPH7WKA_sAj8FDQx"
FIELDS = ("season", "week", "pos", "managers", "player", "points", "note", "updated_at")


def fetch():
    url = ("%s/rest/v1/dot_overrides?select=%s&season=eq.%d&order=week,pos"
           % (SUPABASE_URL, ",".join(FIELDS), yc.SEASON))
    req = urllib.request.Request(url, headers={"apikey": PUBLISHABLE_KEY, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    try:
        rows = fetch()
    except Exception as e:  # network, or the table isn't there yet
        print("Couldn't read the Dot Pot fixes (%s); keeping %s as it is." % (e, yc.OVERRIDES_FILE.name))
        return
    rows = [{k: r.get(k) for k in FIELDS} for r in rows if isinstance(r, dict)]
    text = json.dumps({"season": yc.SEASON, "overrides": rows}, indent=2) + "\n"
    print("%d Dot Pot fix(es) for %d" % (len(rows), yc.SEASON))
    out = yc.OVERRIDES_FILE
    if args.dry_run:
        print(text)
        return
    if out.exists() and out.read_text(encoding="utf-8") == text:
        print("No change.")
        return
    tmp = str(out) + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, out)
    print("wrote %s" % out)


if __name__ == "__main__":
    main()

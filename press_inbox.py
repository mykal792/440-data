#!/usr/bin/env python3
"""
press_inbox.py - hands Claude's Press Room picks (who's up + his questions) to the commissioner on the site.

Stand-alone, run by the press scheduled task (never by a workflow). Same key as update_inbox.py (INBOX_BOT_KEY).
The plans live in Supabase (440andfriends migration 085: press_plans). The commish picks, changes and sends them in
Setup (/podium/?setup); nothing here ever reaches a member. How to choose and write: .claude/skills/press-questions/SKILL.md

    python3 press_inbox.py waiting               # who has had a turn, plans sent back with notes, sent ones to learn from (JSON)
    python3 press_inbox.py check plan.json       # check a plan without sending it
    python3 press_inbox.py put plan.json --week 16 --note "Why these three"      # --week = the week just played
                                                 # --pair = a two-man week, the first two go together
    python3 press_inbox.py add plan.json --week 16  # one more man for a week that's already in (the rest stays; works after some were sent)
    python3 press_inbox.py done <id>             # learned from a sent plan

plan.json = [{"key": "greg", "why": "one line", "topic": "the losing streak",
              "questions": [{"by": "dottie", "intro": "full", "mood": "good", "text": "..."}]}]   best pick first, 1 to 3 of them
"""

import argparse
import json
import sys
from pathlib import Path

import yahoo_common as yc
from update_inbox import rpc

# the reporters, how they open, and his quiet face: PRESS in the site's src/data/league.js, keep in step
BY = ("dottie", "rex", "norm", "vince")
INTRO = ("full", "short", "name", "again", "none")
MOOD = ("good", "flat", "bad")


def problems(plan):
    if not isinstance(plan, list) or not 1 <= len(plan) <= 3:
        return ["One to three picks, best first."]
    out = []
    if len({p.get("key") for p in plan}) < len(plan):
        out.append("The same member is in there twice.")
    for p in plan:
        who, qs = p.get("key", "?"), p.get("questions") or []
        if not 1 <= len(p.get("why", "")) <= 240:
            out.append("%s: the reason has to be 1 to 240 characters." % who)
        if not 1 <= len(p.get("topic", "")) <= 80:
            out.append("%s: the topic has to be 1 to 80 characters." % who)
        if not 4 <= len(qs) <= 5:
            out.append("%s: four or five questions." % who)
        met = set()
        for n, q in enumerate(qs, 1):
            at = "%s question %d: " % (who, n)
            for f, ok in (("by", BY), ("intro", INTRO), ("mood", MOOD)):
                if q.get(f) not in ok:
                    out.append(at + "%s has to be one of %s." % (f, ", ".join(ok)))
            if not 1 <= len(q.get("text", "")) <= 320:
                out.append(at + "the words have to be 1 to 320 characters.")
            if (q.get("intro") == "again") != (q.get("by") in met) and q.get("intro") != "none":
                out.append(at + "'again' is for a reporter's second question, and only then.")
            met.add(q.get("by"))
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("waiting")
    sub.add_parser("check").add_argument("file")
    p = sub.add_parser("put")
    p.add_argument("file")
    p.add_argument("--week", type=int, required=True, help="the week just played")
    p.add_argument("--note", default=None, help="a sentence or two to the commish")
    p.add_argument("--pair", action="store_true", help="a two-man week (the title game): the first two picks go together")
    p.add_argument("--season", type=int, default=yc.SEASON)
    p = sub.add_parser("add")
    p.add_argument("file")
    p.add_argument("--week", type=int, required=True)
    p.add_argument("--season", type=int, default=yc.SEASON)
    sub.add_parser("done").add_argument("id", type=int)
    a = ap.parse_args()

    if a.cmd == "waiting":
        print(json.dumps(rpc("bot_press", {}), indent=1, ensure_ascii=False))
    elif a.cmd == "done":
        rpc("bot_press_done", {"p_id": a.id})
        print("Plan %d is done." % a.id)
    else:
        plan = json.loads(Path(a.file).read_text(encoding="utf-8"))
        bad = problems(plan)
        if bad:
            sys.exit("\n".join(bad))
        if a.cmd == "put" and a.pair and len(plan) < 2:
            sys.exit("A two-man week needs two picks.")
        if a.cmd == "check":
            print("Looks right.")
            return
        if a.cmd == "add":
            if len(plan) != 1:
                sys.exit("Add one man at a time.")
            print("Added to plan %s: %s" % (rpc("bot_press_add", {"p_season": a.season, "p_week": a.week, "p_pick": plan[0]}), plan[0]["key"]))
            return
        did = rpc("bot_press_put", {"p_season": a.season, "p_week": a.week, "p_picks": plan, "p_reply": a.note, "p_pair": a.pair})
        print("In the inbox: plan %s (%s)" % (did, ", ".join(p["key"] for p in plan)))


if __name__ == "__main__":
    main()

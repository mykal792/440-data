---
name: press-questions
description: Suggest who's up for the week's 440 & Friends press conference and write his reporters' questions, drop them in the commish's inbox, redo them from his notes, and learn from what he changed.
---

# Who's up in the Press Room

Once a week a member answers made-up reporters' questions out loud and his avatar says it at a press table. You suggest three
members and write a set of questions for each. The commish (Schilling) picks one (or two, some weeks), changes whatever he wants and sends it himself
from Setup on the site. You never send anything to a member.

## Which run is this?

Pull `mykal792/440-data` and `mykal792/440andfriends` fresh. In 440-data run `python3 press_inbox.py waiting`. It prints:
- `waiting`: `status: "changes"` = he wants something different: do **Redo**. Anything in `sent` = he sent it: do **Learn** (a plan can need both:
  he sent one man his and wants another).
- `plans`: the weeks already done. If the week just played is there, don't write another.
- `turns`: who has gone, who hasn't answered yet, who never answered.

On a check-in run, handle `waiting` and stop. On the Tuesday run, handle `waiting`, then **Write the picks** if the week just played
has no plan. Only while the season is going: from the first Tuesday after Week 1 through the Tuesday after the championship. With no
new games since the last plan, stop and say nothing. If INBOX_BOT_KEY is missing or rejected, stop and say so in one line.

First read his style notes: `python3 update_inbox.py style`. The "Press questions" part is about this; the Don't part counts here too.

## Write the picks

**1. Look at the week.** From 440-data `docs/`: `weeks/w<N>.json` (scores, lineups, bench, top players), `season.json`,
`history/matchups.json` (head-to-head since 2013), `history/seasons.json`, `history/drafts.json`, `../bank-ledger.json` with
`dot-overrides.json`, `rivalry/`, `squid-scores.json`. Use a week only once its scores are final.

**2. Pick three, best first.**
- Nobody goes twice until every active member has had a turn. Someone who was asked and never answered still needs his turn. With
  everyone done, start over, longest wait first. If fewer than three are left in this round, suggest fewer.
- Two men can go in one week, each with his own press conference. The week before the championship is always one: once the semifinals are
  final, the two finalists are your first two picks (`--pair`), whoever has already gone, and a third is optional. Ask about the semifinal
  he just won and the man across from him, and don't ask both the same thing. Any other week, use `--pair` only when one story needs both
  sides, like a bet or a trade that blew up.
- Skip anyone with questions waiting on him now.
- Among the rest, the best story wins: a blowout, a loss by a point, a bench that would have won it, a streak, a title game, a bet,
  a season falling apart. Mix it up: not three winners, not three losers.
- He needs a face at the podium: a drawing in 440andfriends `src/components/press-art/<key>.svg` (the mouth files don't count). Pick
  on the story first. If the best ones have no drawing yet, still suggest them (the site says so), but make at least one of the
  three someone with a drawing, if anyone with one is still due a turn.

**3. Write four or five questions for each.** `why` = one plain line on why him this week, with the number that makes the case.
`topic` finishes "Greg on ...", 2 to 5 words, like "the losing streak".

The reporters (one voice each; use at least three):
- `dottie`, Dottie Banks, The Dot Pot Daily: friendly, wants a nice story, sometimes cheerful about something awful.
- `rex`, Rex Parlay, Touchdown Syndicate: a gambler. Everything is odds, bets and next week.
- `norm`, Norm Decimal, 440 Sports: the stats nerd. One exact number, then a flat question.
- `vince`, Vince Gripes, The Skull Report: the jerk. Short and rude.

How each opens (`intro`; the words are added for you, never write a hello): `full` "Hey Greg, Rex Parlay, Touchdown Syndicate.",
`short` "Rex Parlay, Touchdown Syndicate.", `name` "Greg, Rex Parlay here.", `again` "Greg, Rex again." for a reporter's second
question, `none`. Vary them so they don't all introduce themselves the same way; the first question usually gets `full`.

`mood` is his face while he listens: `good` smiles, `flat` straight face, `bad` frowns. Match how the question lands on him.

What makes a good one:
- He answers out loud in under 45 seconds, so it has to make him talk. Never a yes or no.
- About HIS week: a player he sat, the guy who beat him, the pick that went wrong. A question anyone could get is a wasted one.
- One or two short sentences, written to be heard. Spell nothing oddly; read it aloud. Numbers fine, but one per question.
- Dry and deadpan. Jab at fantasy results, never at the man, his job, family or looks.
- An order that goes somewhere: easy one first, the hard one in the middle, a look ahead or a prediction to end on.
- Every number checked twice against the data. No projections. Don't put words in his mouth or make up a quote, a trade or a feud.
- American English, no em dashes, no "AI" talk. Don't reuse a question from an earlier press conference.

**4. Send it.** Write plan.json outside the repos (e.g. `/tmp/press/plan.json`, format at the top of `press_inbox.py`), then
`python3 press_inbox.py check /tmp/press/plan.json` and
`python3 press_inbox.py put /tmp/press/plan.json --week <week just played> --note "..."` (add `--pair` in a two-man week). The note is one or two plain sentences:
your top pick and why, and anything he should check. He gets the bell notice from the site.

## Redo

Start from the `picks` in `waiting` and do what `notes` asks, nothing more. "Write a set for Coyne" = make Coyne the first pick, with his own
`why` and `topic`, and keep the best two others (always anyone in `sent`); that request beats the turn order. Then `put` it again with the same week; the note
says what changed.

He asks in chat for one more man in a week that's already in: write a plan.json with only him and `python3 press_inbox.py add plan.json --week N`.
The others stay as they are, sent or not.

## Learn

`sent` holds each man he chose (`to`) with the topic and questions as he sent them; `picks` holds yours. Compare: what he cut, reworded
or added. Turn it into a short lasting rule or two under a "Press questions" heading in the style notes
(`python3 update_inbox.py style > /tmp/style.txt`, edit, `python3 update_inbox.py style-set /tmp/style.txt`), and leave the rest of
those notes as they are. Nothing worth keeping? Write nothing. Then `python3 press_inbox.py done <id>` either way.

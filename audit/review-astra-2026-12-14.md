# Astra's independent review (14 Dec 2026): what was applied

Source: `audit\astra-review-2026-12-14.md`, copied unchanged from
`%TEMP%\RC-live-demo-audits\astra-review-2026-12-14.md` (SHA-256
`efb49a4d61a04a50fcd3796fd5194c2fec60e4db01034c14994c5dc3477671a7`, same as the source).

Tarek's instruction (14 Dec, 09:51Z): "check this if there anything not required it's ok to not apply".
The coordinator's triage applied that: do the items that change what the room sees or what the
fallback plays, and skip what can wait until after the talk. Every finding is listed below.

| # | Decision | What was done, or why not |
| --- | --- | --- |
| A1 | ACCEPT (blocker) | An answer with no successful query has a red box on the message and on its Compare card: "No workbook query: this figure was not computed from the data". The Compare box adds "(ran 0 queries)" or "(N failed queries)". The finished tool line stays visible and says "Ran 0 queries". The same code runs for live and recorded runs. `known` and `complete` now need at least one successful query, so an empty list no longer counts as success. Checked in Edge with a scripted model (`tests\noquery_check.py`): live, failed-query-only and replayed. Not done: holding the model's prose off screen while it streams, and drawing figures from result cells (Astra's "strict promise"). Those are bigger changes; the box makes the gap visible instead. |
| A2 | ACCEPT | `replay\pinned.txt` pins one complete take per question and mode. The current six were checked and pinned with `python -m app.replay pin`. `app.replay.select` uses the same rule for both modes: the pinned take if it is current and complete, else the newest complete one. "Complete" means `stop_reason == "answer"` with a non-empty answer. New runs are still saved as history but never replace a pinned take. A take cut at the output or step limit is never played, even if pinned. |
| A3 | ACCEPT | The browser keeps each verified take by id (its events must end with a complete done event). A failed refresh keeps the cache and shows "Replay: refresh failed". The header counts takes held in the browser ("Replay N of 6"), not takes on the server. R never cancels a live run for a take the browser does not hold. run_demo's readiness note says the count is on the server and that the header shows the browser's. Not done: a recorded-run button usable from an empty page. |
| A4 | ACCEPT | The Compare section is now "Tables and date filters". A new "Calculation" line keeps operators, for example "(sum of AMT_LC from INV_HDR) minus (sum of AMT_LC from CN_HDR)". The step summary uses it too. "Other filters" shows other WHERE conditions as written, such as `STS = 'PD'`. A shape the parser does not read exactly (GROUP BY, CTE, CASE...) gets no calculation line. Not done: showing the approved workbook definition beside it. |
| A5 | ACCEPT | Every unknown period now reads "No period extracted — see the SQL". The page never says "no date filter". The parser receives the workbook's DATE/TIMESTAMP columns. A date column filtered in a way it does not read marks the period incomplete. That covers current_date, a subquery, IN, IS NULL, a JOIN ON, HAVING and CASE. No query and failed queries are shown apart (A1). Tests use Astra's two examples and five siblings, with hand-written expectations. |
| A6 | ACCEPT (part) | Asking clears that mode's card at once. When the two cards hold different questions, a yellow note says so. Recorded cards keep their "Recorded run" label. SKIP: keying cards by question, showing only the final step's facts, and the "Queries during this run" wording. These are not needed on stage, where Tarek asks the same question in both modes. |
| A7 | ACCEPT | Token totals are labelled "total input + output tokens across calls, incl. cached input". The answer and the facts are larger and bold. The token, step and second figures shrink from 36 px to 19 px, and the bar from 14 px to a 6 px line at 70% opacity. The README no longer promises less time. |
| A8 | ACCEPT | When a run finishes, final stats and Compare show the server's own seconds from the done event; the stopwatch still runs live. The 120 s banner now reads "Reminder: this is taking a while". Not done: an earlier recovery cue. |
| A9 | ACCEPT | `app.warm` writes `runs\warm-state.json` (model, Ollama address, both prompts' hashes, time). `/health` reports `warmed`, true only for this model, this Ollama, both modes' current prompts and within keep_alive. The header says "Model loaded" until then and "Model ready" after. `tests\rehearsal.py` uses the Ollama run_demo started (`runs\run_demo-state.json`), prints it and names it in the report. `--ollama-host` overrides. |
| A10 | SKIP | Stronger checker assertions, fixed expected facts and run-id matching. These are test hardening with no change on stage; after the talk. One part was done anyway: both page checks now build the card lines with `tests\card_facts.py`, which mirrors the page and has its own tests. |
| A11 | ACCEPT (part) | A rehearsal pass now needs `stop_reason == "answer"` (test included). SKIP: separating SQL validity, answer consistency and completion, and catching prose that disowns its figure. That is a scorer redesign, after the talk. |
| A12 | SKIP | Worker memory, thread and byte budgets. No audience SQL is taken live; after the talk. |
| A13 | SKIP | Maintainability (double parse, owners of dates, shared normalisation, global state). Astra also says no rewrite before the talk. |
| A14 | ACCEPT | README brought in line with the current UI: semantic layer scope, no promise of less time, the header states, Compare contents, the no-query box, pinned recordings and how to re-pin, rehearsal endpoint and pass rule. CLAUDE.md lists `app.replay list` and the seconds rule. |
| Post-conference control run | SKIP | Not before the talk. |

New and changed checks are listed in the commit. `tests\noquery_check.py` uses a scripted stand-in
for the model. Its replies say "SCRIPTED TEST REPLY" and run against a temporary replay folder, so
nothing it produces reaches the real recordings.

## Independent review of these fixes

A multi-agent workflow ran four read-only reviewers (SQL facts, replay, page, warm-up/rehearsal/docs).
A verifier tried to refute each finding with probes. 19 were confirmed and 1 was refuted (that the
Compare cards no longer fit at 1920x1080). All 19 are fixed:

| Finding | Fix |
| --- | --- |
| A period from one subquery was shown for the whole figure (all invoices minus Q3 credit notes read as "Q3", complete) | A SELECT that reads a table without a range of its own now makes the period incomplete. QUALIFY and ORDER BY ... LIMIT in a subquery do the same |
| Other-filter text lost its column (`STS NOT LIKE` shown as `LIKE`), and the offsets were bytes, not characters | Text runs from the leftmost location in the condition to its end, on UTF-8 bytes. JOIN ON conditions are included; join keys (`a.X = b.Y`) are left out |
| "Calculation" was claimed for COALESCE with a non-zero fallback, IN/EXISTS subqueries and grouped or limited subqueries | None of these get a calculation line |
| The step summary dropped the outer table | Fixed |
| A query that read no table (`SELECT 1250000*1.08`) counted as a workbook query | Only a successful query that read a workbook table counts. Otherwise the no-query box shows, with "N queries read no table" |
| The cutoff banner offered R for a take the browser did not hold; a failed download could drop a held take | The banner offers R only for a held take. The previous playable take for that question and mode is kept until the new one loads, and the failed download is reported |
| The header counted server ids, not playable takes | It counts questions and modes with a playable take in this browser |
| A busy-rejected ask left the card empty; an empty card said "No run yet" after a failed run | Busy restores the card. An empty card after an attempt says "No answer yet for the last question asked in this mode" |
| "Warmed" expired after 2 h while in use, survived restarts and failed warm-ups, was shared between Ollama addresses, and run_demo printed LIVE ANSWERS READY on "loaded" | There is one record per Ollama address (localhost and 127.0.0.1 are the same). app.warm deletes it first. /health deletes it when the model is unloaded. There is no time limit. run_demo deletes old records at start and stop, and prints LIVE ANSWERS READY only when the app reports `warmed` and the warm-up exited 0 |
| Rehearsal used a launcher Ollama that was not proven cloud-off or not running | It uses that Ollama only when replay_only is empty and `/api/version` answers |

The live Edge check (`tests\browser_check.py`) assumed R would find no recording. It now leaves R to
`tests\replay_check.py` when a recording exists, because R correctly replaces the live run.

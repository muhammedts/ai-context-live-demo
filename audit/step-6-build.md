# Step 6: rehearsal script (built, not run)

The coordinator relayed Tarek's word of 14 December 2026: build `tests\rehearsal.py` per PLAN.md, but
don't run the long rehearsal; Tarek rehearses himself.

| File | What |
|---|---|
| `tests\rehearsal.py` | For each of the three rehearsal questions (`config.yaml` `questions:`), N runs per mode (`--runs`, default 10), alternating which mode goes first. It warms up first the way run_demo does (`app.warm`, skip with `--no-warm`). |
| `tests\test_rehearsal.py` | With a scripted Ollama: a run becomes a row with cached tokens per step, an error is a failed row (never left out), and the summary gives passes, median, worst and over-cutoff counts. |

What it writes to `audit\rehearsal.md`:
- one row per run as soon as it ends: the answer as given, the scorer verdict, steps, queries, input, output, cached and total tokens, cached tokens per step (from the run log), seconds and how the run ended;
- then a summary per question and mode: passes, the median and worst of total tokens, steps and seconds, runs over the cutoff (`stage_cutoff_seconds`, 120), and runs that did not end with a complete answer.

Nothing in it sets a target. Every number is what the model did.

How to run it (about 60 runs, roughly 45 minutes on this laptop):

```powershell
.\.venv\Scripts\python.exe -B tests\rehearsal.py
.\.venv\Scripts\python.exe -B tests\rehearsal.py --runs 3 --out audit\rehearsal-short.md
```

Checks: `tests\test_rehearsal.py` 3 passed. The live rehearsal has not been run.

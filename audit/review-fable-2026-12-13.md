# Code review (Fable 5.2, 13 December 2026): decisions

The source is the review of main 5347a91 and step-5 5a5f366, a Claude Doc:
https://claude.ai/artifact/V6DQRwoCt1PUA71wJny3SH. This list follows the coordinator's summary of
it. Order of work, set by Tarek's coordinator: the step 2/5 re-audit fixes first, then the realistic
data estate, then these items. Each goes in its own commit on main and is merged into step-5.

| Item | What | Decision | Reason |
|---|---|---|---|
| R1 | Compare cards and query summaries lead with substance from the model's own SQL: the answer, the period and the tables used (parsed from the run's queries, never invented). The query summary line adds the date range ("DOC_DT from 2026-07-15 to 2026-10-14"). Tokens, steps and time move to the second line. | ACCEPT (done 14 Dec) | 48e050d. Query rows and Compare cards show the period and the tables of the run's own SQL, from DuckDB's parser. A date condition it cannot read exactly (OR, NOT, CASE, year()/date_trunc(), intervals, a repeated bound) is pointed to ("see the query"), never guessed: an independent review found the first version could state a wrong period. The answer itself stays the model's text. Recordings made before R1 get the facts from their own recorded SQL when served (step-5). Checked in Edge: the cards equal the run logs (Data only: DOC_DT from 2026-07-15, before 2026-10-15; Data + Context: DOC_DT from 2026-07-01 to 2026-09-30). |
| R2 | Prompt cache: measure whether Ollama's cache only helps an exact repeat (the revenue question without "?", seconds and cached tokens per step). Warm every config question in both modes (`app/warm.py`, read from config), and try a warm-up holding the system prompt only. Report cached tokens per step. | ACCEPT, measured; warm-every-question REJECTED (14 Dec) | cba1484 (step-5), `audit/cache-probe.md`, 8 real runs on the demo's Ollama. Only the last question warmed in a mode stays fully cached (3,854 of 3,858 tokens, about 40 s). Any other question reuses only the system-prompt part (about 2,836), and after warming all three questions the first one took 82 s. So the warm-up keeps one question per mode (config.yaml's first, read from config) and Tarek's "warm both" stands. Cached tokens per step are in the table. |
| R3a | Arrow Up in an empty composer recalls the last question. | ACCEPT (done 14 Dec) | 0a03087. Page check covers it. |
| R3b | An R picker when there is no exact match. | WAIT | Waiting for Tarek's word. |
| R4a | Faster labelled replay. | WAIT | Waiting for Tarek's word. |
| R4c | Load the six verified recordings into the page at start. | ACCEPT (done 14 Dec) | d973ee9 (step-5). Replay check: 6 recordings in memory, 0 fetches when R is pressed. |
| R5 | Scorer acceptance definition. | WAIT | Waiting for Tarek's word. |
| R6 | A "Prompt" button next to "Data" that shows the exact system prompt of each mode side by side, served by the same function the loop uses. | ACCEPT (done 14 Dec) | 1411cf8. GET /prompts returns `Demo.system_prompt(mode)` and the tool; the page check compares the view with it. |
| R7 | Remove "new tokens" from the page. | WAIT | Waiting for Tarek's word. |
| R8 | Carry Ollama's `done_reason` through the loop: a reply cut at the output limit gets its own stop reason ("cut at output limit"), shown on the page and counted in reports. | ACCEPT (done 14 Dec) | 13640f7. Stop reason `output_limit`, shown as "Cut at output limit"; run summaries count it. |
| R9 | Fix stale PLAN.md lines (mode 2 receives the semantic layer, one prompt template, styles.css, no graduate assets, prompt sizes as measured). Check the 1,195 vs 1,229 token claim against the logs and correct the notes. Keep the fairness sentence in PLAN.md only and link to it from the other docs. | ACCEPT (done 14 Dec) | The documents must match the code. Fixed in PLAN.md: what each mode receives (with measured prompt sizes), the data engine line, the one prompt template, `styles.css`, no image assets. The 1,195 claim was wrong: the logs show 1,229 in both modes; the step 2/3 notes carry a correction. The fairness sentence is not repeated in README or docs. It stays in `CLAUDE.md` and `PROMPT_CLAUDE_CODE.md` only because they are verbatim copies of PLAN's own agent prompt. |
| C1 | `OllamaError` with a `code` field, and one `fail(code, msg)` helper. | ACCEPT (done 14 Dec) | ef4135b. |
| C2 | A `create_app(...)` factory instead of class-level global state. | DEFERRED (14 Dec) | Every route and both branches' tests use the module-level app and STATE. Rewriting them now means the same refactor on two unmerged branches days before the talk, with no change on stage. Do it after step-5 is merged into main. |
| C3 | A `/config` endpoint read by the page, the warm-up and run_demo: no regex parsing of YAML, no hard-coded cutoff, labels or workbook-specific placeholder. | ACCEPT (done 14 Dec) | a00747e (GET /config: cutoff, replay speed, placeholder, mode labels; the page starts from it) and 3c3bd03 (step-5: run_demo reads config through `python -m app.server --print-config`, no regex). The warm-up reads its question from config (cba1484). |
| C4 | Report unmatched ctx rows at load, and document the TABLE_NAME/COLUMN_NAME convention. | ACCEPT (done 14 Dec) | 04cb23c. |
| C5 | Remove the unused `context_text`, or mark it test-only. | ACCEPT (done 14 Dec) | 587cb34: marked test/CLI only. |
| C6 | Replace the pandas inserts with DuckDB `executemany`, and drop pandas/numpy if nothing else needs them. | REJECT (after measuring, 14 Dec) | First marked ACCEPT. Measured on the estate workbook (3,764 rows): `executemany` 3.86 s, a multi-row VALUES insert 0.40 s, the current all-object pandas frame 0.08 s. Step 1 chose the frame for this reason (`audit\step-1-build.md`). The workbook loads in the app, in the SQL worker and in many tests, so pandas stays. The unused pandas import in `tests\test_workbook.py` is removed. |
| C7 | Close the parent DuckDB connection after loading. | ACCEPT (done 14 Dec) | 587cb34. |
| C8 | `web/app.js`: render inline code, put the question back on a busy reply, delete prototype leftovers (play's "real" clock, sampleNote, syncSample). | ACCEPT (done 14 Dec) | 161c0c1. |
| C9 | A GitHub Actions workflow on windows-latest that runs the suite on push. | ACCEPT (done 14 Dec) | `.github/workflows/tests.yml`: the offline suite on windows-latest on every push, Python 3.12, the pinned requirements. No model, browser or launcher in CI. |
| C10 | Five tests fail on Linux: make them skip off Windows, with a clear reason, only if they are genuinely Windows-specific. | NOT DONE | There is no Linux run on this laptop to find the five tests, and the CI runs on Windows like the stage laptop. Each test would need its own check before any skip, so none is skipped blindly. |
| C11 | Delete the merged `wip-semantic-layer` branch. | ACCEPT (done 14 Dec) | `git log main..wip-semantic-layer` is empty: every commit is in main. Deleted locally with `git branch -d` and on GitHub with `git push origin --delete` (it was at 8fb560f). |

## Independent review of these fixes (14 Dec 2026)

**How it was run**
- Four reviewers worked independently and read-only, each on one area:
  - the Python server and SQL;
  - the page;
  - the launcher and test scripts;
  - the hard rules.
- A second agent then tried to refute every finding.
- All 8 findings were confirmed, and no hard-rule violation was found.

**What was fixed (all in 48e050d on main and the step-5 merge after it)**
1. R1 could state a wrong period. Cases: UNION, CASE, NOT, NOT BETWEEN, OR, two tables' columns combined, a second bound dropped. Now only plain AND-ed comparisons are summarised; anything else is flagged "see the query".
2. R1 said "no date filter" for date filters it could not read: year()/quarter(), date_trunc, timestamps, intervals. These are now flagged, not stated, and timestamps are read.
3. Replays of recordings saved before R1 would show "Tables read: none". The server now derives the facts from each recording's own SQL when serving it. The sealed file is unchanged, and a test proves both.
4. The R1 check broke the documented `browser_check.py --no-ask` mode. It now runs only when questions were asked.
5. Escape closed the hidden picker before the visible Data or Prompt dialog. Open dialogs now close first.
6. With /config failing, the page stayed silent and a click on Send reloaded it. The status now says the settings are not loaded, and the form never submits natively.
7. run_demo used the venv before its "venv missing" check. The check now comes first.
8. cache_probe wrote its report only at the end. It now keeps each row as the row finishes.

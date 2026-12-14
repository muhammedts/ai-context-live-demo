# Code review (Fable 5.2, 13 December 2026): decisions

The source is the review of main 5347a91 and step-5 5a5f366, a Claude Doc:
https://claude.ai/artifact/V6DQRwoCt1PUA71wJny3SH. This list follows the coordinator's summary of
it. Order of work, set by Tarek's coordinator: the step 2/5 re-audit fixes first, then the realistic
data estate, then these items. Each goes in its own commit on main and is merged into step-5.

| Item | What | Decision | Reason |
|---|---|---|---|
| R1 | Compare cards and query summaries lead with substance from the model's own SQL: the answer, the period and the tables used (parsed from the run's queries, never invented). The query summary line adds the date range ("DOC_DT from 2026-07-15 to 2026-10-14"). Tokens, steps and time move to the second line. | ACCEPT | The room should see *why* the answers differ (wrong period, wrong tables) and not only the token counts. Everything comes from the SQL the model ran. |
| R2 | Prompt cache: measure whether Ollama's cache only helps an exact repeat (the revenue question without "?", seconds and cached tokens per step). Warm every config question in both modes (`app/warm.py`, read from config), and try a warm-up holding the system prompt only. Report cached tokens per step. | ACCEPT | Tarek now types the question, so the warm-up must not depend on an exact repeat. |
| R3a | Arrow Up in an empty composer recalls the last question. | ACCEPT | Mode 2 gets exactly what was typed in mode 1. |
| R3b | An R picker when there is no exact match. | WAIT | Waiting for Tarek's word. |
| R4a | Faster labelled replay. | WAIT | Waiting for Tarek's word. |
| R4c | Load the six verified recordings into the page at start. | ACCEPT | R must not depend on the server at the moment it is pressed. |
| R5 | Scorer acceptance definition. | WAIT | Waiting for Tarek's word. |
| R6 | A "Prompt" button next to "Data" that shows the exact system prompt of each mode side by side, served by the same function the loop uses. | ACCEPT | Shows the audience what "context" means, and that no answer is given. |
| R7 | Remove "new tokens" from the page. | WAIT | Waiting for Tarek's word. |
| R8 | Carry Ollama's `done_reason` through the loop: a reply cut at the output limit gets its own stop reason ("cut at output limit"), shown on the page and counted in reports. | ACCEPT | A cut reply must never look like a normal answer. |
| R9 | Fix stale PLAN.md lines (mode 2 receives the semantic layer, one prompt template, styles.css, no graduate assets, prompt sizes as measured). Check the 1,195 vs 1,229 token claim against the logs and correct the notes. Keep the fairness sentence in PLAN.md only and link to it from the other docs. | ACCEPT (done 14 Dec) | The documents must match the code. Fixed in PLAN.md: what each mode receives (with measured prompt sizes), the data engine line, the one prompt template, `styles.css`, no image assets. The 1,195 claim was wrong: the logs show 1,229 in both modes; the step 2/3 notes carry a correction. The fairness sentence is not repeated in README or docs. It stays in `CLAUDE.md` and `PROMPT_CLAUDE_CODE.md` only because they are verbatim copies of PLAN's own agent prompt. |
| C1 | `OllamaError` with a `code` field, and one `fail(code, msg)` helper. | ACCEPT | One error path. |
| C2 | A `create_app(...)` factory instead of class-level global state. | ACCEPT | Tests and the launcher stop sharing state. |
| C3 | A `/config` endpoint read by the page, the warm-up and run_demo: no regex parsing of YAML, no hard-coded cutoff, labels or workbook-specific placeholder. | ACCEPT | One source of truth. |
| C4 | Report unmatched ctx rows at load, and document the TABLE_NAME/COLUMN_NAME convention. | ACCEPT | A typo in a context sheet must not pass silently. |
| C5 | Remove the unused `context_text`, or mark it test-only. | ACCEPT | It is used by the leak tests, so it will be marked test-only. |
| C6 | Replace the pandas inserts with DuckDB `executemany`, and drop pandas/numpy if nothing else needs them. | REJECT (after measuring, 14 Dec) | First marked ACCEPT. Measured on the estate workbook (3,764 rows): `executemany` 3.86 s, a multi-row VALUES insert 0.40 s, the current all-object pandas frame 0.08 s. Step 1 chose the frame for this reason (`audit\step-1-build.md`). The workbook loads in the app, in the SQL worker and in many tests, so pandas stays. The unused pandas import in `tests\test_workbook.py` is removed. |
| C7 | Close the parent DuckDB connection after loading. | ACCEPT | |
| C8 | `web/app.js`: render inline code, put the question back on a busy reply, delete prototype leftovers (play's "real" clock, sampleNote, syncSample). | ACCEPT | |
| C9 | A GitHub Actions workflow on windows-latest that runs the suite on push. | ACCEPT (done 14 Dec) | `.github/workflows/tests.yml`: the offline suite on windows-latest on every push, Python 3.12, the pinned requirements. No model, browser or launcher in CI. |
| C10 | Five tests fail on Linux: make them skip off Windows, with a clear reason, only if they are genuinely Windows-specific. | NOT DONE | There is no Linux run on this laptop to find the five tests, and the CI runs on Windows like the stage laptop. Each test would need its own check before any skip, so none is skipped blindly. |
| C11 | Delete the merged `wip-semantic-layer` branch. | ACCEPT (done 14 Dec) | `git log main..wip-semantic-layer` is empty: every commit is in main. Deleted locally with `git branch -d` and on GitHub with `git push origin --delete` (it was at 8fb560f). |

# Where I stopped (13 December 2026, laptop hibernated)

Branch `wip-semantic-layer` (from main at c518887). Step 5 work is on branch `step-5`.

## Done on this branch (not yet audited, not on main)
- Semantic layer for mode 2 (Tarek's decision): `data\make_demo_data.py` ctx_ sheets are now
  ctx_metrics, ctx_tables, ctx_columns, ctx_rules (data sheets and sums unchanged; workbook regenerated).
  `app\workbook.py` builds `semantic_text`; `app\prompts.py` puts it in place of the raw schema in mode 2.
  Mode 2 prompt 1,195 tokens vs mode 1's 1,229.
- "New tokens" (input not from cache + output) in server events, `app\ask.py`, `tests\check_run_logs.py`,
  answers and Compare on the page.
- Fairness rule rewritten in PLAN.md, CLAUDE.md, AGENTS.md, PROMPT_CLAUDE_CODE.md, PROMPT_CODEX.md.
- Tests: request-diff (only the data block differs), semantic layer tests, cash and segment scorers
  (`tests\score.py`, `tests\test_score_other.py`). Full suite: 404 passed before the scorer file was added.
- `tests\step2_runs.py`: --question, --ollama-host, New column.

## Stopped mid-way
- Measurement cancelled after 4 of 20 revenue runs (`audit\semantic-runs-revenue.md`, partial):
  mode 2 PASS 2/2 (2,841 total, 391-1,408 new tokens, 43-83 s); mode 1 fail 2/2 (3,007 total, 64-66 s).
- Segment question: the 4B model still writes uncorrelated scalar subqueries in mode 2 (wrong answer)
  in 3 trials with different metric wording. Needs a decision (e.g. a governed revenue view in the
  semantic layer, or another preset question).

## Next steps
1. Run the full suite; rerun the measurement:
   `tests\step2_runs.py --pairs 10 --ollama-host http://127.0.0.1:11435 --out audit\semantic-runs-revenue.md`
   then `--pairs 3 --question cash --question segment --out audit\semantic-runs-cash-segment.md`.
2. README numbers and table; "Semantic layer" section in audit\step-2-3-build.md.
3. Restart the 8765 server (old code) and rerun browser checks (Edge/Chrome), then merge to main, push.
4. Merge main into step-5; re-record the 6 replay runs (workbook and prompt hashes changed); finish step 5.
5. Demo Ollama (port 11435) was left running for hibernate; stop it with `run_demo.ps1 -Stop` in the step-5 worktree.

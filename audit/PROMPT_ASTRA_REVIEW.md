# Prompt for Astra: independent review of the whole live demo

Copy everything below the line into Astra.

---

You are an independent senior reviewer: not an auditor ticking a checklist, and not a tester re-running steps.
Review the whole thing (design, code, the stage experience and the story it tells) and tell me what you would
change and why. I want your own judgement, including where you disagree with decisions already made.

## What it is

A live demo for my conference talk "Modern Data Platforms: Building an AI-Ready Data Foundation". One small
local model (Ollama, qwen3.5:4b, CPU only, no internet) answers the same business question twice over the same
Excel workbook:

- **Data only**: the model gets the raw schema with sample rows.
- **Data + Context**: the model gets a semantic layer built from the workbook's ctx_ sheets, in place of the raw schema.

Everything else is identical: the model, settings, question, tool (one read-only SQL tool), step limit and data.
The point on stage: with context, the answer is correct, cheaper and faster. Every number on screen must come
from the model's own SQL and the server's events. Nothing may be hard-coded, and the model is never told to be wrong.

## Where it is

- Folder: `D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\`
  (private repo https://github.com/muhammedts/ai-context-live-demo).
- Branch `main` is the app. Branch `step-5` (worktree `.worktrees\step-5`) adds recorded-run replay (key R),
  the one-click launcher `run_demo.bat` / `run_demo.ps1`, the warm-up `app\warm.py` and the rehearsal script.
  Review step-5 as the version that will go on stage.
- Start with `PLAN.md` (the specification and its decisions), `README.md`, `CLAUDE.md`, then:
  - `app\`: `server.py` (loop and API), `workbook.py` (schema text and semantic layer), `prompts.py`,
    `sqltool.py`, `replay.py`, `warm.py`;
  - `web\`: the page;
  - `data\make_demo_data.py`: how the workbook and its realistic "data estate" of decoy tables are generated;
  - `tests\`.
- Evidence you can read:
  - `audit\` holds the build notes per step, the Codex audits, `estate-measurement.md`, `cache-probe.md`,
    `review-fable-2026-12-13.md` (an earlier code review and what was done with each item) and screenshots;
  - `runs\` holds a JSON-lines log of every real run.

## What I want from you

1. **Design and story**
   - Does the demo prove what the talk claims, fairly?
   - Where could a sharp audience member say "that's rigged" or "that's not how it works in real life"?
   - Is the Data only vs Data + Context difference shown in a way a non-technical audience gets in 30 seconds?
2. **Correctness and robustness on stage**
   - What can go wrong live: model variance, timing, the 120 s cutoff, cache state, the busy lock, replay, the laptop?
   - How likely is each, and what would you change?
3. **Code quality**
   - Structure, naming, duplication, error handling, things that are harder than they need to be, dead code.
   - Be concrete: file, line, and what you would write instead.
4. **The data and the semantic layer**
   - Is the workbook realistic enough?
   - Is the context the model gets a believable "AI-ready foundation", or does it leak the answer?
5. **Security and the hard rules**
   - No internet at run time, localhost only, read-only SQL, nothing hard-coded, fresh conversation per run,
     the same inputs except the schema/semantic swap.
   - Try to break them.
6. **Tests and checks**
   - What do they really prove, and what do they miss?
   - Name any check that could pass while the thing it checks is broken.
7. **Enhancements**
   - What would make the demo clearly better for the talk? Rank them by value for the audience against effort
     and risk before the talk.
   - Include things nobody asked for.

## Rules while you review

- Read-only.
  - Do not change, add or delete files in the repo, except your own report.
  - Do not commit, push, merge, or switch branches in the main checkout.
- Do not touch the pptx/docx files in the parent folder.
- You may run the offline test suite: `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider`.
- You may start the app on port 8766 with the demo's own Ollama on 11435 (`run_demo.ps1 -AppPort 8766`) for
  a few real runs.
  - Stop only the processes you started.
  - Leave the Ollama app on 11434 and anything on 8765 alone.
- No internet is needed. Do not send any file or data anywhere.

## Your report

Write one Markdown file to `%TEMP%\RC-live-demo-audits\astra-review-2026-12-14.md`:

- **Summary.** A one-paragraph verdict: would you put this on stage as it is?
- **Findings.** One table with ID, area, severity (blocker / important / minor), what is wrong, evidence
  (file:line, command and its output, or a run log), and what you would do.
  - Only things you checked yourself.
  - Mark anything you could not verify as such.
- **Disagreements.** Decisions in PLAN.md you would make differently, and why.
- **Enhancements.** A ranked list with value, effort and risk.
- **Not reviewed.** What you did not cover.

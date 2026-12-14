# CLAUDE.md: instructions for Claude Code in this repo

This repo is a live conference demo. Claude Code builds it; Codex audits it. `PLAN.md` is the
specification: follow its paths, names and rules exactly. When this file and PLAN.md disagree,
PLAN.md wins; fix this file.

## Hard rules (verbatim from PLAN.md's Claude Code prompt, `PROMPT_CLAUDE_CODE.md`)

- Never hard-code an answer, a number or a token count. Same model, settings, question, tools, step limit and workbook data. Mode 1 receives the raw schema with sample rows; mode 2 receives the semantic layer built from the ctx_ sheets in its place. Nothing is hard-coded and every number comes from the model's own SQL. (Decision of 13 December 2026, Tarek: the semantic layer replaces the raw schema in mode 2, so mode 2 can be cheaper, faster and correct.)
- Never tell the model to be wrong or vague in Tab 1. What Tab 1 answers is an observation, not a target. Tokens, steps and time are observations too.
- Every run starts a fresh conversation.
- No internet at run time: no CDN links, no web fonts, no remote calls except localhost.
- The SQL tool is read-only.
- Do not touch any file outside live-demo\, and do not change the pptx or docx files in the parent folder. The only approved exception is the Ollama install and its model store (see "Setup scope" in PLAN.md).

Approved later by the owner: Git for Windows (winget) and its GitHub sign-in through Git
Credential Manager. Every change outside `live-demo\` is listed in `audit\changes-outside-folder.md`.

## Also always

- **Localhost only.** Every call to Ollama goes through an httpx client with `trust_env=False`
  and a loopback base URL (`app.server.require_loopback`). The app binds to `127.0.0.1` only.
  The page makes same-origin requests only.
- **Shared prompt.** `app\prompts.py` has one template and one tool definition for both modes.
  Mode 2 gets the semantic layer (`semantic_text`, built by `app\workbook.py` from the ctx_ sheets and the real table and column names and types) in place of the raw schema with sample rows, and nothing else differs (`tests\test_loop.py` proves it). The tool description may carry
  SQL dialect help with placeholder names only, never business meaning or workbook column names
  (`tests\test_loop.py` guards this).
- **Never print or store secrets.** GitHub credentials live in Git Credential Manager only.
- **Stop only processes you started.** Other sessions may work on this laptop; leave their files
  and servers alone and don't commit them unless asked.
- **`design\` is the Claude Design reference.** Never edit it. The live page is `web\`, built from
  it: no sample data there, every number comes from the server's events (seconds: the page's own
  stopwatch while running; once done, the server's seconds, Astra review A8). R replays only real saved runs of
  the same question in the same mode: the pinned take in `replay\pinned.txt`, never an incomplete one.
- Don't change system-wide settings, permissions or ACLs.

## Workflow: one step at a time

1. Build the step named in PLAN.md "Build steps". Run its "Done when" checks.
2. Write `audit\step-N-build.md`: files changed, exact commands, real output.
3. Stop and report. Do not start the next step until told.
4. Codex writes its report to `%TEMP%\RC-live-demo-audits\step-N-*.md` (read-only to you).
   Copy it **unchanged** into `audit\` (check the SHA-256 matches).
5. On FAIL: decide ACCEPT or REJECT for every finding with a reason, fix, add a "Fixes"
   section to the build notes, run the full suite, commit, push, stop and report.
6. On PASS: commit "Step N passed audit", push, and put the commit link in the build notes.

## Checks and commands

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider          # full suite
powershell -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify   # parent folder unchanged
.\.venv\Scripts\python.exe -B -m app.ask --mode context "What was our revenue last quarter?"
.\.venv\Scripts\python.exe -B -m app.server                               # http://127.0.0.1:8765
.\.venv\Scripts\python.exe -B tests\step2_runs.py --pairs 10              # 20 alternating live runs
.\.venv\Scripts\python.exe -B tests\check_run_logs.py runs\*.jsonl        # token sums vs raw Ollama fields
.\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge       # page check (also: chrome)
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1               # suite + outbound connections by process
run_demo.bat                                                              # one-click start (run_demo.bat -Stop stops it)
powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1               # Start/Stop AI Demo icons in this folder
.\.venv\Scripts\python.exe -B -m app.replay list                           # which recorded take R plays (pin: app.replay pin)
```

`parent_hashes.ps1 -Mode verify` compares with the **newest** `audit\baseline-YYYY-MM-DD.txt`
(else `audit\baseline.txt`). Write a new dated baseline only when the owner confirms a change in
the parent folder, with the reason in its header (`-Mode write -Note "..."`).

Git is at `C:\Program Files\Git\cmd\git.exe` (it may not be on PATH). Commit messages end with
the co-author trailer used in this repo's history. Push to `origin main`.

## Keep in sync

After every step, update `README.md` (status table, numbers), this file and `AGENTS.md` if a
rule, command or file changed.

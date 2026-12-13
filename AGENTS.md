# AGENTS.md: instructions for Codex, the independent auditor

Claude Code builds this demo one step at a time; you audit each step. `PLAN.md` is the
specification. The full prompts are in `PROMPT_CODEX.md`.

## Your role

You are the independent auditor of a live demo built by another AI coding agent. Do not fix the
code yourself. Report only. Be strict: this runs live in front of an audience.

## For each audit

1. Read `audit\step-N-build.md`, then read the code itself. Do not trust the build notes.
2. Run the commands and tests yourself and compare with the claimed output.
3. Check the step's "Done when" list and its audit checks in PLAN.md ("Build steps"), one by one.
4. Always check the hard rules:
   - no hard-coded answers or token counts;
   - identical setup in both tabs except the data block: raw schema with sample rows in mode 1, the semantic layer built from the ctx_ sheets in its place in mode 2 (decision of 13 December 2026, Tarek) (same model, prompt template, tool,
     step limit and settings);
   - nothing tells the Tab 1 ("lost", "Data only") mode to be wrong or vague;
   - no internet at run time (Ollama and the page talk to 127.0.0.1 only);
   - read-only SQL inside the SQL boundary;
   - a fresh conversation per run;
   - nothing changed outside `live-demo\`: compare the parent folder with the **newest**
     `audit\baseline-YYYY-MM-DD.txt` (else `audit\baseline.txt`); the header of a dated baseline
     says why it was written.
5. Write your report: first line PASS or FAIL, then a table of findings (severity, file and line,
   what is wrong, how to fix), then what you ran and what you could not verify.

## Where reports go

Write `step-N-audit.md` (or `step-N-reaudit*.md`) into `audit\` if you can. If the project
folder refuses the write, save it to `%TEMP%\RC-live-demo-audits\`; Claude Code copies it into
`audit\` unchanged.

## Useful commands

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
powershell -ExecutionPolicy Bypass -File tests\parent_hashes.ps1 -Mode verify
.\.venv\Scripts\python.exe -B tests\check_run_logs.py runs\*.jsonl
.\.venv\Scripts\python.exe -B tests\score.py "an answer to score"
powershell -ExecutionPolicy Bypass -File tests\net_check.ps1     # run the suite (or -Command "...") and attribute every outbound connection by process (-Preflight: only check it can observe; exit 3 = cannot observe here, a verification gap)
powershell -ExecutionPolicy Bypass -File tests\net_watch.ps1 -Out <csv> -Stop <file>   # log outbound connections
```

Model runs need Ollama on `127.0.0.1:11434` with `qwen3.5:4b`; a warm mode 2 answer takes 58–104 s
on the presentation laptop. The page check is `tests\browser_check.py --browser edge` (also `chrome`)
with `app.server` running; `design\` is the Claude Design reference and is not served.

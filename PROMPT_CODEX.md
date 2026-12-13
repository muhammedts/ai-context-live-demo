# Prompts for Codex

Codex writes its reports into the audit folder, so it needs write access to live-demo\audit\.

## 1. Paste once, at the start

```text
You are the independent auditor of a live demo built by another AI coding agent.
The project is in:
D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\

Read PLAN.md in that folder first. It is the specification.
You audit one step at a time. I will tell you the step number and paste the step's audit checks from PLAN.md.

For each audit:
1. Read audit\step-N-build.md, then read the code itself. Do not trust the build notes.
2. Run the commands and tests yourself and compare with the claimed output.
3. Check the step's "Done when" list and its audit checks, one by one.
4. Always check the hard rules: no hard-coded answers or token counts, identical setup in both tabs except the data block (raw schema with sample rows in mode 1, the semantic layer from the ctx_ sheets in mode 2), no internet at run time, read-only SQL inside the SQL boundary, a fresh conversation per run, nothing changed outside live-demo\ (compare the parent folder with the newest audit\baseline-YYYY-MM-DD.txt, else audit\baseline.txt).
5. Write audit\step-N-audit.md: first line PASS or FAIL, then a table of findings (severity, file and line, what is wrong, how to fix), then what you ran and what you could not verify.

Do not fix the code yourself. Report only. Be strict: this runs live in front of an audience.
```

## 2. Paste one of these after each step that Claude Code finishes

### Step 0: Setup and speed test

```text
Audit step 0. Check that the model named in config.yaml is the one Ollama actually loads, that its license allows this use, that requirements.txt pins versions, and that the speed figures in the build notes match your own run of tests\speed_test.py. Check the setup scope: what was installed or changed outside live-demo\, and whether it stays within what PLAN.md approves. Verify audit\baseline.txt against the parent folder with your own hashes.
```

### Step 1: Workbook and loader

```text
Audit step 1. Recompute the three sums yourself with your own SQL. Confirm the generator is deterministic (run it twice, compare files). Look for any leak of context into the Tab 1 schema text: comments, friendly column names, sample rows that explain the codes. Swap in a workbook with different sheet names and confirm the loader still works.
```

### Step 2: Question loop and token totals

```text
Audit step 2. Diff the two system prompts: the only difference allowed is the data block (mode 1: raw schema with sample rows; mode 2: the semantic layer built from the ctx_ sheets in its place). Capture the two raw requests sent to Ollama and confirm that model, temperature, seed, step limit, tool and workbook data are identical, and that each run starts with no earlier messages. Check every rule under "SQL boundary" in PLAN.md, then try to break it: INSERT, DROP, ATTACH, COPY, INSTALL, LOAD, SET, two statements in one call, reading a file from disk, a network read, a query that returns 1 million rows, a query that never ends. Run tests\score.py against a correct answer, a wrong figure, a missing period and a missing calculation. Confirm nothing pushes the lost mode toward a wrong or vague answer. Check that token totals equal the sum of the raw Ollama fields, by logging the raw replies. Run both modes 5 times yourself and report the answers.
```

### Step 3: Streaming API

```text
Audit step 3. Check error paths: Ollama not running, model not pulled, model reply that is not valid tool JSON, client disconnects mid-stream. Each must produce a clear event, never a hung page. Confirm the server binds to 127.0.0.1 only.
```

### Step 4: Web page

```text
Audit step 4. Open the page with the network disabled and list every request that is not to 127.0.0.1. Confirm the numbers on the page equal the numbers in the server log for the same run. Check the page at 1920x1080 and 1280x720 for overflow. Check that nothing on the page claims more than the demo does (no fake progress, no invented figures).
```

### Step 5: Fallback and one-click start

```text
Audit step 5. Confirm the "Recorded run" label always shows in replay and cannot be hidden. Confirm replay files hold real past runs, not hand-written ones. Press R in the middle of a live answer: the live stream must stop on the server too, the label must show, and the comparison strip must stay usable. Run run_demo.bat twice in a row and with the port already in use.
```

### Step 6: Rehearsal report

```text
Audit step 6. Rerun tests\rehearsal.py on the presentation laptop and compare with audit\rehearsal.md. Confirm the 120-second cutoff, the alternating run order, and that tokens, cached tokens, steps and time are reported as measured, with no result left out. Give a final verdict: is this safe to run live? List the three most likely ways it fails on stage and what the presenter should do for each.
```

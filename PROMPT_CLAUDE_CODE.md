# Prompt for Claude Code

Paste the block below into Claude Code once, at the start. The specification is PLAN.md in this folder.

```text
You are building a live demo for a conference talk.
Work only inside this folder:
D:\Cowork\RC_events\Modern Data Platforms Building an AI-Ready Data Foundation\live-demo\

Read PLAN.md in that folder first. It is the specification. Follow its paths, names and rules exactly.

Build ONE step at a time, starting with step 0.
After each step:
1. Run the checks listed under "Done when" for that step.
2. Write audit\step-N-build.md with: files created or changed, the exact commands to run it, and the real output of the checks.
3. Stop and tell me the step is ready for audit. Do not start the next step.

When I say "audit N is in", read audit\step-N-audit.md. Fix every finding, add a "Fixes" section to step-N-build.md, and stop again.

Hard rules:
- Never hard-code an answer, a number or a token count. Both tabs use the same model, tools, step limit and settings. The only difference is the ctx_ sheets.
- Never tell the model to be wrong or vague in Tab 1. What Tab 1 answers is an observation, not a target. Tokens, steps and time are observations too.
- Every run starts a fresh conversation.
- No internet at run time: no CDN links, no web fonts, no remote calls except localhost.
- The SQL tool is read-only.
- Do not touch any file outside live-demo\, and do not change the pptx or docx files in the parent folder. The only approved exception is the Ollama install and its model store (see "Setup scope" in PLAN.md).
```

After each Codex audit, tell Claude Code: `audit N is in` (N is the step number).

# Cleanup proposal for `live-demo\` (13 December 2026)

Tarek asked to clean the folder of unnecessary files and audits. This is the **list only**:
nothing has been moved or deleted. It runs after Tarek's OK. Archiving is preferred to deleting:
"ARCHIVE" moves a file into an archive folder and keeps it (in Git when it was in Git), so
every move can be undone. Links in the build notes that point to a moved file are updated in the
same commit.

Inventory taken read-only from the main checkout at commit 9244761 (sizes on disk).

## Keep (needed by the plan, the app, the tests or Codex)

| Path | Size | In Git | Why it stays |
| --- | ---: | --- | --- |
| `PLAN.md`, `README.md`, `CLAUDE.md`, `AGENTS.md`, `config.yaml`, `requirements.txt`, `.gitignore` | 42 KB | yes | Specification, docs, settings |
| `PROMPT_CLAUDE_CODE.md`, `PROMPT_CODEX.md`, `PROMPT_CLAUDE_DESIGN.md` | 13 KB | yes | The prompts the build and audits follow |
| `app\`, `web\`, `data\` | 169 KB | yes | The demo |
| `design\` | 69 KB | yes | Claude Design source, the reference for `web\` |
| `tests\` (all except `net_watch.ps1`, see below) | 140 KB | yes | Tests, scorer, run/log/browser/network checks, baseline verifier, step 0 benchmark |
| `audit\step-N-build.md` (0, 1, 2-3, 4; step 5 to come) | 185 KB | yes | Current build notes |
| Latest audit report per step: `step-0-reaudit.md`, `step-1-reaudit-3.md`, `step-2-4-reaudit.md` (steps 2 and 4), `step-2-3-4-audit.md` (step 3 PASS) | 31 KB | yes | The verdict each step stands on |
| `audit\baseline-2026-12-13.txt`, `audit\baseline.txt` | 7 KB | yes | Parent-folder hashes: the newest is checked; the original shows the one owner-confirmed change |
| `audit\changes-outside-folder.md` | 3 KB | yes | Record of every approved change outside `live-demo\` |
| `audit\step-2-runs.md` | 7 KB | yes | The 20-run table Codex re-scores |
| `audit\net-check-suite.csv`, `audit\net-check-suite-fallback.csv` | 20 KB | yes | Current connection-attribution evidence |
| `audit\step-4-screens\` (32 files) | 3,007 KB | yes | Step 4 evidence. Note: the Chrome screenshots predate the banner fix; I suggest re-running the Chrome check rather than archiving them |
| `replay\` (step 5) | | yes (the recorded runs) | The fallback recordings |
| `runs\` logs named in an audit note or browser report (45 files) | ~2,000 KB | no (ignored) | Raw Ollama logs behind the audited numbers |
| `.venv\` | 218 MB | no (ignored) | The Python environment |
| `tools\` | 54 MB | no (ignored) | Portable Python 3.12.10 that `.venv` is built on |
| `.git\` | 9 MB | | Repository |

## Archive (kept, moved out of the way)

| Path | Size | In Git | Action | Why |
| --- | ---: | --- | --- | --- |
| `audit\step-0-audit.md` | 9 KB | yes | ARCHIVE to `audit\archive\` | Superseded by `step-0-reaudit.md` (PASS) |
| `audit\step-1-audit.md`, `step-1-reaudit.md`, `step-1-reaudit-2.md` | 22 KB | yes | ARCHIVE to `audit\archive\` | Superseded by `step-1-reaudit-3.md` (PASS) |
| `audit\step-2-3-audit.md` | 11 KB | yes | ARCHIVE to `audit\archive\` | Superseded by `step-2-3-4-audit.md` and `step-2-4-reaudit.md` |
| `audit\step-2-runs-before-speedup.md` | 7 KB | yes | ARCHIVE to `audit\archive\` | The run table before the 13 Dec speed-up; the shipped prompt is measured in `step-2-runs.md` |
| `audit\net-watch-suite.csv`, `audit\net-watch-model.csv` | 30 KB | yes | ARCHIVE to `audit\archive\` | First connection samples (no process-tree attribution); replaced by the `net-check-*.csv` files |
| `tests\net_watch.ps1` | 3 KB | yes | ARCHIVE to `tests\archive\` | Replaced by `tests\net_check.ps1`, which also follows the process tree and checks it can observe |
| `runs\` logs not named in any audit note or report (25 files: prompt tuning runs from before the shipped prompt, browser-check runs after the audits, warm-up and step 5 test runs) | 846 KB | no (ignored) | ARCHIVE to `runs\archive\` | Not evidence for any audited number; kept on the laptop in case someone asks |

When the old audit reports move, the links to them in `step-0-build.md`, `step-1-build.md`,
`step-2-3-build.md`, `README.md` and `PROMPT_CODEX.md` are changed to `audit/archive/...`.

## Delete (truly disposable; nothing refers to them)

| Path | Size | In Git | Action | Why |
| --- | ---: | --- | --- | --- |
| `.browser-profiles\` | 0 KB (empty folder) | no (ignored) | DELETE | Temporary browser profiles; `tests\browser_check.py` creates and removes them on each run |
| `audit\codex\` | 0 KB (empty folder) | no | DELETE | Empty; Codex writes its reports to `%TEMP%\RC-live-demo-audits\` |
| `replay\` on main (empty folder from 12 Dec) | 0 KB | no | none needed | Step 5 fills it with the recorded runs when the step-5 branch is merged |
| `.worktrees\step-5\` | 3.9 MB | no (ignored) | DELETE after step 5 is merged (`git worktree remove`) | The step-5 working copy; its commits live on the `step-5` branch |

No `__pycache__` folders, Office lock files or temp files were found inside `live-demo\` (Python
runs with `-B`). Nothing outside `live-demo\` is touched.

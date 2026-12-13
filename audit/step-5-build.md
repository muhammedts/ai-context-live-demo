# Step 5 build notes: recorded-run fallback and one-click start

Built on branch `step-5` (worktree `.worktrees\step-5`), 13 December 2026, with main merged in
(semantic layer, credit-notes preset, "Data + Context" label). Tested on the demo's own ports,
Ollama 11435 and app 8766, so the tray Ollama on 11434 is not touched.

## What was built

| File | What |
| --- | --- |
| `app\replay.py` | Every successful live run is saved to `replay\` as one JSON record: the exact event stream with timings, question, mode, model, config/workbook/prompt SHA-256, the run log name and its SHA-256, and a SHA-256 seal over the record. A record whose seal does not match is refused. `index()` marks a record `current` only when model, config, workbook and prompt still match. |
| `app\server.py` | Saves each `done` run; `GET /recorded` lists records; `GET /recorded/{id}` serves one; R during a live answer cancels the run on the server (log ends `cancelled`, busy lock released). |
| `web\app.js` | R (or the banner's button) plays the newest current recording of the same question and mode at its recorded speed, with "Recorded run" on the message, in the header and on the Compare card (the label comes from the record, never from the page state, and cannot be turned off). No recording: "No recorded run for this question", nothing plays. |
| `app\warm.py` | Sends each mode's exact first request (num_predict 1) so the model and both prompts are loaded and cached before the talk. |
| `run_demo.bat`, `run_demo.ps1` | One-click start: Ollama with `OLLAMA_NO_CLOUD=1` for that process only, proven from its own log ("Ollama cloud disabled: true"); detects the tray Ollama and **asks** before closing it (default no; never closes it when nobody can answer); reuses its own Ollama and a running app on a second start; refuses a port held by another program; warms the model; checks health; opens the page; `-Stop` stops only what it started (state in `runs\run_demo-state.json`). |
| `tests\test_replay.py`, `tests\conftest.py` | Record, seal, tamper, index and endpoint tests. |
| `tests\replay_check.py` | Headless Edge, internet blocked: banner offers R only with a recording, R cancels the live run on the server, the label shows everywhere, Compare stays usable, replay works with Ollama stopped. |
| `tests\browser_check.py` | `--app` (loopback only). Both browser checks now stop the browser's whole process tree and anything still on their test profile (earlier runs left headless Edge processes behind; I stopped them). |
| `audit\network-off-checklist.md` | The cable-out test for Tarek (I do not switch adapters off). |

## Recorded runs (`replay\`, 6 records, all current)

Recorded through the app on 8766 (a loop that POSTs /ask once per question and mode; nothing
edited). Their run logs, plus those of the superseded segment pair and the browser-check run, are in
`audit\step-5-recorded-logs\`: `check_run_logs.py` says 9 of 9 logs match, and each record's
`run_log_sha256` matches its copied log.

| Record | Question | Mode | Answer | Scorer | Total tokens | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| 182420-776-lost | Revenue | Data only | 17,115,692 (15 Jul–14 Oct) | fail | 3,014 | 55.9 |
| 182458-672-context | Revenue | Data + Context | 9.2 million SAR, 1 Jul–30 Sep 2026 | pass | 2,839 | 37.8 |
| 182617-716-lost | Cash | Data only | 8,357,841 (15 Jul–14 Oct) | fail | 2,896 | 79.0 |
| 182711-590-context | Cash | Data + Context | SAR 7.6 million | pass | 2,722 | 53.8 |
| 185013-820-lost | Credit notes | Data only | 684,508 (Oct 2025–Mar 2026) | fail | 2,722 | 50.8 |
| 185128-627-context | Credit notes | Data + Context | 800,000 SAR (0.8M), Q3 2026 | pass | 2,890 | 74.8 |

`replay\superseded\`: the 5 recordings made before the semantic layer (old prompt, no longer
`current`), the segment pair (question replaced), and one revenue run the browser check saved.

## Checks

| Check | Result |
| --- | --- |
| Full suite | `445 passed, 1 warning` |
| `run_demo.ps1 -OllamaPort 11435 -AppPort 8766 -StopTrayOllama no -NoBrowser` from cold (model not loaded) | 79.8 s, 92.4 s and **128.4 s** (warm-up 66.7 + 45.1 s while the laptop was busy). Under 2 minutes twice, over once: the target holds only when nothing else uses the CPU. Cloud off PROVEN each time. |
| Second start | 6.2 s: reuses its own Ollama (cloud-off line re-read) and the running app |
| Start, second start, `-Stop` (fix) | The second start used to record the reused app as "not started by run_demo" (the venv's python.exe hands the port to a child process), so `-Stop` left it running. Now it recognises its own app by the parent process and stops the whole tree with `taskkill /T`: start 16.1 s (`-NoWarm`), second start reuses both, `-Stop` stops app and Ollama, 0 listeners left on 8766/11435. |
| Port held by another program (11436) | exit 1, "Port 11436 is used by python.exe …, not by Ollama. Close it, then run again." |
| Tray Ollama present, nobody to answer | leaves it running (fix after the incident below) |
| `tests\replay_check.py --browser edge --app http://127.0.0.1:8766 --stop-ollama-pid <demo>` | exit 0: banner "Taking longer than usual · press R to play the recorded run" with a recording; R → live run log ends `cancelled`, server free; replay 56.0 s wall for a 55.85 s recording; "Recorded run" pill, header badge and Compare card; status "offline" and a question errors `ollama_down` with Ollama stopped, R still replays; no overflow; 0 non-local requests. Screens: `audit\step-5-screens\edge-*`. |
| `tests\browser_check.py --browser edge --app http://127.0.0.1:8766` | exit 0, no overflow in 8 views, 0 non-local requests, "Data + Context" in the switch, tags and Compare, the credit-notes chip shows. Screens: `audit\step-5-screens\label-check\`. |
| Network off | **Not done by me**: `audit\network-off-checklist.md` for Tarek. |

## Incident: the tray Ollama was closed without asking (fixed)

At 18:13 I ran `run_demo.ps1` from my tools on the default ports. Its "Close it now? [Y/n]" got an
empty answer (no console), which counted as yes, and it closed Tarek's tray Ollama. I stopped the
demo's Ollama and restarted the tray app at 18:21 (back on 11434). Fix: when nobody can answer it
never closes the tray Ollama, and the default answer is now no (`[y/N]`). Since then I test only on
11435/8766 with `-StopTrayOllama no`.

## Not done / open

- The cable-out test (Tarek, checklist above).
- Chrome runs of the two browser checks (Edge only this time).
- Cleanup (`audit\cleanup-proposal.md`): nothing moved; waiting for Tarek's OK.

## Fixes (step 2-5 audit, at 6b36e4c)

Codex's report, copied unchanged: [audit/step-2-5-audit.md](step-2-5-audit.md) (SHA-256
41c30d96…5735c, matches the original). Step 2 findings are fixed on main (see
`audit\step-2-3-build.md`, "Fixes (step 2-5 audit)") and merged here; the 6 recordings re-score as
before under the stricter scorers with their own queries (3 Data + Context pass, 3 Data only fail).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 4 | The second start launched another Ollama on the same port (the HTTP probe could not tell who owned the port; CIM restricted) | ACCEPT | `run_demo.ps1`: the listener is found by Get-NetTCPConnection, else netstat, else a direct connect test (owner "unknown"); process details by CIM, else Get-Process. The earlier demo Ollama is reused only when it is the same process (pid + start time), still holds its port (owner, or its own "Listening on 127.0.0.1:<port>" log line when the owner cannot be read) and its log proves cloud-off; otherwise it is stopped first. A newly started Ollama must stay alive, log "Listening on" for its port and answer, and the port must not belong to another pid, before it is recorded; otherwise it is stopped and the launcher fails with the log's last lines. A port held by something else fails with its name. |
| 5 | The launcher continued when cloud-off was unproven (declined tray shutdown, or no proof line) | ACCEPT | Fail closed. The tray is never used for live answers: when 11434 is taken the demo's own Ollama runs on the demo port 11435 (config port + 1) and the tray stays (it is closed only on an explicit "y" or `-StopTrayOllama yes`). If the serving Ollama's log does not prove cloud-off, that Ollama is stopped and the app starts with `--replay-only`: `/ask` answers `replay_only` (no Ollama call), `/health` says "Replay only: live answers are off (…)", the page header says "Model replay only", and R still plays recordings. An app on the port that run_demo did not start is refused (its Ollama is not proven), and run_demo's own app is restarted when it points at another Ollama or mode. |
| 6 | One cold start took 128.4 s > 120 s | ACCEPT the finding | Page first: the app starts and the page opens before the warm-up; recorded runs work at once and the header shows "Model loading" (health is polled every 5 s until ready). Both times are measured and printed. PLAN.md step 5 now says that "working page" means page open + replay ready, with the live-ready time reported alongside: flagged for Codex, not a silent change. |

Cold starts after the fix (demo Ollama stopped and no model loaded in any Ollama before each run; the
tray Ollama on 11434 idle; one-click sequence with warm-up, `-AppPort 8766 -NoBrowser` because 8765
runs Tarek's app; the browser start returns at once and is not in the time):

| Run | Page ready (page + R) | Live answers ready (warm-up done) |
|---|---|---|
| 1 | 13.1 s | 94.6 s |
| 2 | 11.0 s | 88.1 s |
| 3 | 12.3 s | **122.0 s** |
| 4 (before the replay check) | 13.1 s | 100.5 s |

Page ready is under 2 minutes every time. Live answers were ready in under 2 minutes in 3 of 4 runs;
run 3 took 122.0 s (the warm-up's model load varies, 44 to 67 s, with what else the CPU is doing).

Full suite: `479 passed`.

Other checks, same session: second start 4.0 s page / 14.2 s live, reusing the demo's Ollama and app,
**no second Ollama**; port 11435 held by another program: exit 1, "Port 11435 is also in use, by
python.exe (pid …), and run_demo did not start it"; `-TestCloudUnproven` (test switch: ignores the
cloud-off line): "LIVE ANSWERS OFF", the started Ollama stopped, app replay-only, `/health` 503 with
`replay_only: true`, `/ask` → `replay_only`, 6 recordings ready; `-Stop` stops app and Ollama.
`tests\replay_check.py --browser edge` on the new launcher: exit 0 (banner offers R, R cancels the
live run on the server, labels, Compare, replay with Ollama stopped, no overflow, 0 non-local requests).
New test: `test_replay_only_mode_refuses_live_questions_and_never_calls_ollama`.

## Fixes (step 2-5 re-audit, at dc3df8b)

Codex's report, copied unchanged on main and merged here: [audit/step-2-5-reaudit.md](step-2-5-reaudit.md)
(SHA-256 c980625103ac974c270121c197217a280731fc6fb897289433f821948f73f20d).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 5 | The launcher printed PAGE READY with zero recordings | ACCEPT | `/recorded` now returns `coverage` {expected, ready, missing}: one current, seal-verified recording per preset question (read from `web\app.js`, the page's own list) per mode, so 6. `run_demo.ps1` prints **PAGE READY** only when the page is served AND coverage is 6 of 6; otherwise **PAGE UP, REPLAY NOT READY: N of 6 recordings (missing: ...)**, and the same in the final "Done" line. An unreadable index counts as not ready. The page header shows a red "Replay not ready: N of 6 recordings" pill (or "the recordings could not be read") until all six are there. |
| 6 | `-TestCloudUnproven` only covered a newly started Ollama; a second run reused a proven one in live mode | ACCEPT | The switch now also ignores the cloud-off line of a running demo Ollama, so the reuse path stops it and falls back to replay-only like a clean start. |

New test-only parameter `-ReplayDir` (app: `--replay-dir`) points at another recordings folder, so
the not-ready state can be shown without touching `replay\`. The app is restarted when it differs.

Checks (demo ports 11435/8766, tray Ollama left alone):

| Run | Command | Result |
|---|---|---|
| A | `run_demo.ps1 -AppPort 8766 -NoBrowser -NoWarm` | `PAGE READY in 13.1 s ... Replay ready: 6 of 6 recordings.` |
| B | same, `-ReplayDir <empty folder>` | `PAGE UP, REPLAY NOT READY in 14.1 s ... Replay: 0 of 6 recordings (missing: lost: What was our revenue last quarter?; ...)`; `/recorded` coverage.ready = 0; header screenshot: [replay-not-ready-0-of-6.png](step-5-screens/replay-state/replay-not-ready-0-of-6.png) |
| C | `-NoBrowser -NoWarm -TestCloudUnproven` with a proven demo Ollama already running (reuse path) | `(test: -TestCloudUnproven ignores the cloud-off line of the running Ollama too)`, the earlier Ollama stopped, `LIVE ANSWERS OFF`, app replay-only; `/health` 503, `/ask` gives `replay_only`; nothing left listening on 11435 |
| C0 | clean start with `-TestCloudUnproven` | as before (step 2-5 fixes): replay-only |
| E | `-Stop`, then the real one-click flow: `run_demo.ps1 -AppPort 8766` (default browser, warm-up) | `PAGE READY in 13.9 s ... 6 of 6`; `LIVE ANSWERS READY in 101.9 s`. App log: the launcher's `GET /recorded`, then the browser's `GET /` and `GET /recorded`, then `/health` 503 while the model loads, then 200. |

Tests: `test_recorded_index_reports_replay_coverage_per_preset_and_mode`, `test_preset_questions_are_the_pages`.

## Typed questions (13 December 2026, Tarek: no suggested questions on screen)

Merged from main: the page has no question chips, and the three rehearsal questions are in
`config.yaml` `questions:`. On this branch:

- `app\replay.py` `normalize_question` follows the same rule as the page's `normQuestion`. It ignores
  case, surrounding or repeated whitespace, trailing punctuation and straight or curly apostrophes,
  and nothing else. `/recorded` coverage matches recordings to the rehearsal questions (now read from
  `config.yaml`) with this rule.
- The header pill uses the server's `coverage`, since the page no longer holds a question list.
- Tests: `test_question_matching_ignores_only_trivial_typing_differences` (the 28 cases in
  `tests\question_match_cases.json`, the same ones the page check runs in the browser),
  `test_coverage_counts_a_recording_whose_question_differs_only_trivially`, and
  `test_rehearsal_questions_come_from_config_and_the_header_shows_replay_state`.
- `tests\replay_check.py` now types "what was our  revenue last quarter" (lower case, a double
  space, no question mark). R must still find and play the recording of "What was our revenue last
  quarter?".

Checks after the merge: step-5 suite `593 passed`. `run_demo.ps1 -AppPort 8766 -NoBrowser` printed
`PAGE READY in 13 s ... Replay ready: 6 of 6 recordings.` and `LIVE ANSWERS READY in 90 s`.
`tests\replay_check.py --browser edge` (report: `audit\step-5-screens\edge-replay-report.json`) typed
"what was our  revenue last quarter". The banner offered R. R cancelled the live run (its log ends
`cancelled`) and played the recording of "What was our revenue last quarter?" in 56.1 s (recorded:
55.85 s), labelled as recorded in the message, the header and Compare. With the demo's Ollama stopped,
the typed question failed with `ollama_down` and R still played the recording. No overflow, and 0
non-local requests. The console errors are /health 503s while Ollama was loading or stopped.

## Fixes (step 2-5 re-audit 2, at 5a5f366)

Codex's report, copied unchanged on main and merged here: [audit/step-2-5-reaudit-2.md](step-2-5-reaudit-2.md)
(SHA-256 75e1c66ec43737109bc9a075304abb5c6d7ba77d7806ff733804afbdea8a8e76).

| # | Finding | Decision | Fix |
|---|---|---|---|
| 5 | High: repeated configured questions gave a false 6/6 from two recordings (and one question gave 2/2) | ACCEPT | `rehearsal_questions()` checks `config.yaml` `questions:`: exactly three non-empty questions that stay distinct under the matching rule. Otherwise coverage reports `error`, ready 0 of 6. The launcher prints PAGE UP, REPLAY NOT READY with the reason, and the header shows "Replay not ready: config" with the reason in its tooltip. Valid lists count distinct (question, mode) pairs only. I chose a degraded start over refusing to start, as Codex recommended: the page and live answers still work, and only replay readiness is refused. |
| 6 | Medium: one recording holding `[]` broke the whole index | ACCEPT | `ReplayStore.load` checks that the file holds an object with every required field and type. `index()` catches any error per file, so one bad file never breaks it. Coverage lists unreadable files in `invalid` (counted as missing), the server log prints `recorded run skipped: <file>: <reason>` once per file, and the launcher names them. |
| 7 | Low: the offline checklist still said to click the question | ACCEPT | `audit\network-off-checklist.md`: type the question and press Enter in both modes. |

The header label is now short ("Replay not ready: 5 of 6"), with the missing and unreadable
recordings in its tooltip. The longer text covered the mode switch.

Tests: 7 invalid-config cases, distinct-pair counting with a duplicate recording, 7 malformed files
(`[]`, `null`, `42`, a string, an incomplete object, broken JSON, an empty file) each skipped while the
six good ones still index, and coverage naming a bad file (plus the server log line). Step-5 suite:
`755 passed`.

Live check (`run_demo.ps1 -AppPort 8766 -NoBrowser -NoWarm -ReplayDir <copy with one recording removed
and one holding []>`):

```
PAGE UP, REPLAY NOT READY in 13.9 s: http://127.0.0.1:8766/. Replay: 5 of 6 recordings (skipped unreadable:
20261213-235959-000-context.json: ValueError: not a recorded run (the file holds a JSON list)) (missing:
context: How much did credit notes reduce revenue last quarter?). ...
```

App log: `recorded run skipped: 20261213-235959-000-context.json: ValueError: not a recorded run (the file holds a JSON list)`.
Header: [replay-not-ready-5-of-6-unreadable.png](step-5-screens/replay-state/replay-not-ready-5-of-6-unreadable.png).

## Realistic data estate (14 December 2026)

main's data estate (16 more data tables, `audit\estate-measurement.md`) is merged here. The workbook
hash changed, so the six recordings from 13 December no longer matched it. They are kept in
`replay\superseded\` and were replaced by six new ones, recorded through `/ask` on the demo started
by `run_demo.ps1 -AppPort 8766 -NoBrowser` (its own Ollama on 11435, warm-up done: LIVE ANSWERS READY
in 173 s). Each configured question was asked once per mode:

| Question | Mode | Answer (start) | Total tokens | Seconds |
|---|---|---|---|---|
| Revenue | Data only | 8,757,851, 2026-07-15 to 2026-10-14 | 8,014 | 36.2 |
| Revenue | Data + Context | 9.2 million SAR, 1 July to 30 September 2026 | 3,005 | 39.2 |
| Cash | Data only | 13,773,335, 2025-10-01 to 2026-03-31 | 8,022 | 68.4 |
| Cash | Data + Context | SAR 7.6M, 1 July to 30 September 2026 | 2,894 | 56.1 |
| Credit notes | Data only | 684,508, October 2025 to March 2026 | 8,000 | 65.3 |
| Credit notes | Data + Context | the credit notes in 1 July to 30 September 2026 | 3,054 | 71.3 |

- `/recorded` coverage: 6 of 6, nothing missing or invalid.
- `tests\replay_check.py --browser edge --app http://127.0.0.1:8766 --stop-ollama-pid 11924`:
  - the banner offers R;
  - R cancelled the live run (its log ends "cancelled");
  - replay took 36.4 s for a 36.24 s recording;
  - the server was free right after;
  - with the demo's Ollama stopped, a question failed with `ollama_down` and R still played;
  - non-local requests: none.
  - Screens: `audit\step-5-screens\`.
- Suite: 755 passed.
- `parent_hashes.ps1 -Mode verify`, run from the main checkout: MATCH, 21 of 21 files. Run from
  this worktree, the script looks one folder too deep and lists every file as "baseline only".
- The demo app I started on 8766 is stopped. Tarek's tray Ollama on 11434 was not touched.

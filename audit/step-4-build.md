# Step 4 build notes: web page

> **Step 4 passed audit** (Codex re-audit at 339bbfb, 13 December 2026): [audit/step-2-4-reaudit.md](step-2-4-reaudit.md). The adapters-off run with the real model is a step 5 check.

> **Superseded page (13 December 2026, afternoon).** Tarek asked for a generic AI assistant
> instead of the New hire / Colleague tabs. The page below was replaced by the Claude Design page;
> see "Rebuild: generic AI assistant wired to the server" at the end. The old page and its pictures
> stay in Git history only (commit cd7783a).

Built on 2026-12-13 while Codex audits steps 2 and 3 (commit c92c7f6). Following the
coordinator's working rule for that time, I did not change `app\prompts.py`, the loop, the SQL
boundary or the API behaviour under audit.

## What was added

| File | What it is |
| --- | --- |
| `web\index.html` | The page: top bar with tabs, one panel per tab (built from one template), comparison strip, footer, workbook view |
| `web\style.css` | Royal Cyber colors (navy #003963, orange #E66208, light #F1F4F9, blue #2F86C6, grey #555F6D, light orange #FF9A4D, tint #E3EAF5, border #C9D3E3). System fonts only: Segoe UI, then Calibri |
| `web\app.js` | Plain JavaScript, no libraries. Calls only `/ask`, `/health` and `/workbook` on the same origin |
| `web\assets\graduate.png`, `graduate_happy.png` | Already in place from step 0 |
| `tests\browser_check.py` | Headless Edge/Chrome check: request log, internet probe, both tabs end to end, numbers compared with the server log, screenshots, overflow check |
| `audit\step-4-screens\` | 20 screenshots and 2 JSON reports (Edge and Chrome) |

**The only server change** (`app\server.py`, 4 lines): import `StaticFiles` and, after all API
routes, `app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")`. Mounted
last, so `/ask`, `/health` and `/workbook` win. No other server line changed.

`.gitignore` gained `.browser-profiles/` (the check's temporary browser profiles, deleted after
each run).

## What the page shows

- **Tabs.** "1 New hire" (graduate.png) and "2 Colleague" (graduate_happy.png). Keys 1 and 2
  switch tabs; Enter asks (when the cursor is in the question box, Enter submits the form).
- **Badge.** Four lines, Systems, Numbers, Meaning, Access. Tab 1 has them as questions
  ("Which system holds the revenue?", "Which amounts count, and which do not?", "What does
  'revenue' mean here?", "What may I see and use?"). Tab 2 fills them in ("Billing: invoices,
  credit notes, bank receipts", "Credit notes are subtracted; receipts are cash, not revenue",
  "Revenue means net invoiced sales, by document date", "Read-only queries on the workbook
  tables"). No figure appears in the badge. The badge is page text only; the model never sees it.
- **Three one-click questions** (the same in both tabs):
  1. What was our revenue last quarter?
  2. How much cash did we collect last quarter? (tests receipts vs revenue, a rule in the context sheets)
  3. Which customer segment brought the most revenue last quarter? (needs the customer table join)

  Questions 2 and 3 are untested against the model so far; step 6 rehearses all three.
- **Answer.** Streams from `text` events at 1.75 rem = 28 px at 1920x1080. When a step ends in a
  query, the text written so far moves into that step's detail and the box waits for the next
  text. On `done`, the box shows the server's final answer text.
- **What the AI did.** One line per `step` event: the server's plain-words summary, and "ran",
  "failed" or "refused". A click opens what the AI wrote before the query, the SQL and the
  result or error.
- **Counter bar.** Input, output and total tokens and steps come only from `tokens`, `done` and
  `error` events. Seconds is the page's own clock from the click to the final event, labelled
  "seconds (page clock, question to answer)". It ticks every 0.1 s while a run is live. That is
  the only thing that moves without an event. The server's own time is in the tooltip of
  "Done".
- **Comparison strip.** Under both tabs, the last finished result of each tab: answer (one line,
  ellipsis, full text on hover), total tokens, steps, page seconds. Errors don't overwrite it.
- **Busy and errors.** While a run is live, Ask and the presets are disabled. A `busy` event
  shows "Another question is still running…". Any other `error` event shows "Stopped: " plus the
  server's message, in red. A dropped connection or an unreachable app shows its own message.
- **Workbook view.** "Show the workbook" opens every sheet from `GET /workbook` with its rows.
  It says which sheets both tabs get (data) and which only the Colleague gets (context). Esc
  closes it.
- **Footer.** Model name and status from `/health`, refreshed every 30 s.
- **Step 5 placeholder.** Each answer box has a hidden "Recorded run" label
  (`.recorded-label`), not wired to anything yet.

## Checks

### Offline: every request the browser made

I did not switch the network adapters off. Doing that from a remote session risks cutting my own
connection, and I can't be sure to restore it. Instead, `tests\browser_check.py` starts each
browser with no internet:

- every host name except 127.0.0.1 fails to resolve (`--host-resolver-rules`);
- anything proxied goes to a dead local port (`--proxy-server=127.0.0.1:9`);
- background services, sync, extensions and component updates are off;
- it uses a fresh temporary profile.

It logs every request through the DevTools Network domain. As a control, it fetches
`https://example.com/` from the page once. In both browsers that probe failed
(`blocked: Failed to fetch`). The probe is the check's own request, not the page's.

| Browser | Version | Requests the page made | Not to 127.0.0.1:8765 |
| --- | --- | --- | --- |
| Edge | Edg/159.0.4402.55 | `/`, `/style.css`, `/app.js`, `/health` (several), `/assets/graduate.png`, `/assets/graduate_happy.png`, `POST /ask` ×2, `/workbook` | **0** |
| Chrome | Chrome/158.0.8127.108 | the same list | **0** |

The only console entry in each browser is the failed probe. No exceptions were logged.

**What this does not prove:** that the page works with the cable out and Wi-Fi off on the real
laptop. Step 5's cold-start check is a good place to do that with the presenter at the laptop.
The page source has no URL with a scheme or host: searching `web\*.html`, `*.js` and `*.css`
for `https?://` or `//host` finds nothing.

### Both tabs end to end, and page numbers vs the server log

Run by the script: key 1, then Enter (tab 1); key 2, then a click on the first preset (tab 2).
The page numbers are read from the DOM after `done`. The server values come from the `done`
record of the run log written during that run (`runs\*.jsonl`).

| Browser | Tab | Page: in / out / total / steps | Log: in / out / total / steps | Page s | Log s | Answer same? |
| --- | --- | --- | --- | --- | --- | --- |
| Edge | New hire | 2,394 / 228 / 2,622 / 2 | 2394 / 228 / 2622 / 2 | 59.2 | 59.1 | yes |
| Edge | Colleague | 6,753 / 510 / 7,263 / 3 | 6753 / 510 / 7263 / 3 | 111.6 | 111.59 | yes |
| Chrome | New hire | 2,394 / 228 / 2,622 / 2 | 2394 / 228 / 2622 / 2 | 46.1 | 46.06 | yes |
| Chrome | Colleague | 6,753 / 510 / 7,263 / 3 | 6753 / 510 / 7263 / 3 | 98.1 | 98.06 | yes |

- Every token count and step count on the page equals the server log.
- The comparison strip shows the same values.
- Page seconds are the page clock. They are within 0.1 s of the server time because the page
  and the server run on the same laptop.
- Answers:
  - Tab 2 gave "SAR 9.2M for July 1 to September 30, 2026, calculated as total invoices minus
    credit notes" in both browsers.
  - Tab 1 gave 8,757,851 (invoices only, 15 July to 14 October), as in step 2.

Tab 2 still takes 98 to 112 s. The speed work is the owner's card choice ("speed it up, allow up
to 2 min"). It changes the shared prompt, which is under audit, so it is not in this step. See
the proposals below.

### Layout: 1920x1080 and 1280x720

For each view the script checks the page for anything wider or taller than the window, any
element past the window edge, and any clipped text. Scroll areas and the ellipsis line in the
comparison strip are allowed. Result: **no overflow in any of the 7 views, in either browser**
(1920: tab 1 start, tab 1 done, tab 2 done, workbook; 1280: tab 1, tab 2, workbook).

The page fits in one screen with no page scroll. It scales with the window width
(1 rem = 16 px at 1920, about 10.7 px at 1280).

Screenshots, `audit\step-4-screens\` (each in `edge-` and `chrome-` form):

- `*-1920x1080-tab1-start.png`
- `*-1920x1080-tab1-running.png` (30 s into the run)
- `*-1920x1080-tab1-done.png`
- `*-1920x1080-tab1-sql-open.png`
- `*-1920x1080-tab2-running.png`
- `*-1920x1080-tab2-done.png`
- `*-1920x1080-workbook.png`
- `*-1280x720-tab1.png`, `*-1280x720-tab2.png`, `*-1280x720-workbook.png`
- `edge-report.json`, `chrome-report.json` (full request lists, run numbers, overflow results)

### Nothing claims more than the demo does

- The counters change only on server events. The tokens stay 0 until the first model call ends
  (see the running screenshots).
- There is no progress bar and no estimated time. The page clock is labelled as a clock.
- Every number comes from an event or `/workbook`.
- The footer says "Everything runs on this laptop. No internet." The request log above supports
  it.

### Other

- Full suite: 238 passed, 1 warning (the same Starlette deprecation as before). The static mount
  breaks no API test.
- Parent folder: 21 files, still the one known MISMATCH, `Modern_Data_Platforms_v8_Mixed.pptx`
  saved by PowerPoint at 11:26 (same hash as reported for steps 2–3). Nothing in this step
  writes outside `live-demo\`. I have not rewritten the baseline and am waiting for the owner.
- I started the app server myself for the checks and stopped it afterwards.

## Proposals (not done, because the API and prompt are under audit)

1. **Speed (owner's card: "speed it up, allow up to 2 min").** In the shared prompt, ask for a
   one-sentence final answer and add clearer table hints. The change is identical for both tabs.
   Raise `stage_cutoff_seconds` to 120. To do after the steps 2–3 verdict, then re-measure.
2. **`tokens` events during a model call.** The counters now update only when each model call
   ends, so for the first 30 to 50 s they read 0. The server could send output tokens as they
   stream. This would only make the page livelier; it is not needed for correctness.
3. **`step` event carrying the text before the query.** The page now keeps the streamed text
   itself to show "The AI wrote…" in a step's detail. Sending it in the event would make replay
   (step 5) simpler.

## Commit

Built in commit https://github.com/muhammedts/ai-context-live-demo/commit/cd7783a37b7037b02fdfcef8e792326c6649c7b6 (pushed). This line was added in the next commit.


## Update: steps 2-3 fix round (13 December 2026)

The shared prompt changed (speed-up), so I reran `tests\browser_check.py` in both browsers with
the internet blocked. Requests not to 127.0.0.1:8765: 0 in each. No overflow in any view. Page
numbers equal the server log:

| Browser | Tab | Page in / out / total / steps | Log | Page s | Log s |
| --- | --- | --- | --- | --- | --- |
| Edge | New hire | 2,709 / 303 / 3,012 / 2 | same | 74.1 | 74.03 |
| Edge | Colleague | 4,443 / 265 / 4,708 / 2 | same | 90.7 | 90.66 |
| Chrome | New hire | 2,709 / 303 / 3,012 / 2 | same | 64.9 | 64.93 |
| Chrome | Colleague | 4,443 / 265 / 4,708 / 2 | same | 117.6 | 117.56 |

The screenshots in `audit\step-4-screens\` are from this rerun. This page is replaced next by
the generic assistant design (Tarek's decision).

## Rebuild: generic AI assistant wired to the server (13 December 2026)

Tarek asked for a page "like any other LLM tool", generic, no New hire. He made the design in
Claude Design (canvas `CnudpmALf9o5YydfD3PP2L`) and saved it to `design\`. The coordinator relayed
the wiring brief. `design\` is committed unchanged as the reference (it plays placeholder sample
events and is never served); the live page in `web\` is built from it.

### What changed

| File | Change |
| --- | --- |
| `design\index.html`, `styles.css`, `app.js` | Committed unchanged (Claude Design source, saved 13:59:49). The two `http://` strings in `design\app.js` are the SVG namespace and a sample error message, not requests |
| `web\index.html`, `web\styles.css` | Copied from `design\`. Only changes in index.html: absolute `/styles.css` and `/app.js`, and `<link rel="icon" href="data:,">` so the browser does not ask for `/favicon.ico` |
| `web\app.js` | From `design\app.js`. The `DEMO` sample data (answers, numbers, runs, workbook, stills) is removed. Live: `GET /health` (status dot, model name; refreshed every 30 s and after an error or answer), `GET /workbook` (Data view), `POST /ask` read as server-sent events with `fetch` and a stream reader; Stop aborts the request, which makes the server cancel the model. New `query_started` handling: "Running query N…" shows exactly between `query_started` and that query's `step` event. Page-side error codes for things the server cannot send: `bad_request` (HTTP 422), `network`, `stream_ended`. "Sample data, not connected" footer always hidden. Seconds are the page's stopwatch from the click to each event (as on the old page) |
| `web\style.css`, `web\assets\graduate*.png` | Removed (in Git history: cd7783a) |
| `app\server.py` | One new event: `{"type": "query_started", "step": n, "query_no": q}`, sent just before each SQL query runs. Nothing else changed |
| `tests\test_loop.py`, `tests\test_server.py` | `test_query_started_comes_right_before_each_query` (two queries: started 1, step 1, started 2, step 2); the API event-order test now expects `query_started` |
| `tests\browser_check.py` | Rewritten for the new page's DOM; drives real busy, error, stop, timeout-banner and R states |
| `PLAN.md` | "What the audience sees" describes the generic assistant and the two modes; step 4 build text (files, keys: 1/2/R ignored while typing, Alt+1/Alt+2 everywhere, F11 for Compare at 1280x720); step 5 R rule (same question, same mode, real saved runs only, else "No recorded run for this question"); "On stage": mode 1 after slide 12, mode 2 after slide 13 |
| `README.md`, `CLAUDE.md`, `AGENTS.md` | Page description, `design\` rule, status row |

Kept from the design, as Tarek asked: queries vs steps ("Ran 1 query", "2 steps": a step is a
model call), the stricter R rule, and the key rules. Recorded runs: none are saved yet (step 5),
so `DEMO.recorded` is empty and R shows "No recorded run for this question". It never plays
sample data.

### Checks

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
```

`271 passed, 1 warning in 103.15s` (the warning is Starlette's httpx deprecation notice).

```powershell
.\.venv\Scripts\python.exe -B -m app.server
.\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge
.\.venv\Scripts\python.exe -B tests\browser_check.py --browser chrome
```

Both browsers headless, internet blocked (resolver maps every host to NOTFOUND except 127.0.0.1;
dead proxy). The page is opened with `?cutoff=20` so the timeout banner shows at 20 s instead of
120 s. Reports: `audit\step-4-screens\edge-report.json`, `chrome-report.json`.

| | Edge 159.0.4402.55 | Chrome 158.0.8127.108 |
| --- | --- | --- |
| Requests not to 127.0.0.1 | 0 (only the check's own example.com probe: blocked) | 0 (same) |
| Requests made | page, styles.css, app.js, /workbook, /health ×8, POST /ask ×6 | same, /health ×9 |
| Console | only the blocked probe, the 409 (busy) and the 422 (error) responses | same |
| Overflow at 1920x1080 (empty, both done, Compare, Data) and 1280x720 (chat, Compare, Data) | none | none |
| Header | "Model ready", footer "qwen3.5:4b", sample note hidden | same |
| Stop (real question, Stop after 4 s) | "Stopped · 4.2 s"; the next questions ran, so the server released the lock | "Stopped · 4.0 s" |
| Busy (a second client holds `/ask`, then the page asks) | real 409 → toast "An answer is still running" | same |
| Error (600-character question) | real 422 → "The question was not accepted…", code `bad_request`, Retry | same |
| Timeout banner (cutoff 20 s, mode 1 run) | shown at 30 s | shown |
| R during the run, no saved run | toast "No recorded run for this question", live run kept going | same |
| Data view | demo_data.xlsx, 7 sheets | same |

One real run per mode, asked by keyboard (key 1 or 2, type, Enter). Page numbers against the
`done` record of the same run's log in `runs\`:

| Run | Page: input / output / total / steps / queries / s | Server log | Match |
| --- | --- | --- | --- |
| Edge, mode 1 | 2,709 / 303 / 3,012 / 2 / 1 / 99.1 | 2709 / 303 / 3012 / 2 / 1 / 99.11 | yes |
| Edge, mode 2 | 4,443 / 265 / 4,708 / 2 / 1 / 107.6 | 4443 / 265 / 4708 / 2 / 1 / 107.59 | yes |
| Chrome, mode 1 | 2,709 / 303 / 3,012 / 2 / 1 / 114.2 | 2709 / 303 / 3012 / 2 / 1 / 114.14 | yes |
| Chrome, mode 2 | 4,443 / 265 / 4,708 / 2 / 1 / 114.7 | 4443 / 265 / 4708 / 2 / 1 / 114.65 | yes |

The Compare cards show the same totals, steps and seconds. Answers: mode 1 "17,115,692 …
INV_HDR and RCPT … July 15 to October 14"; mode 2 "SAR 9.2M … July 1 to September 30, 2026 …
invoices minus credit notes" (both the same as in the 20-run table).

Not triggered for real: `ollama_down`, `model_missing`, `timeout` and `bad_tool_call`. They need
Ollama stopped, the model removed, a stalled model or a malformed reply, and I did not stop or
change the Ollama install. The server side of each is covered by the test suite (fake Ollama);
the page shows them with the design's error bubble. At 30 s into the mode 1 run the label still
said "No queries yet": the model had not asked for a query yet, which is what the server said.

Screenshots (replacing the old ones in `audit\step-4-screens\`): per browser at 1920x1080
`empty`, `stopped`, `busy`, `error`, `running-timeout-banner`, `r-no-recorded-run`, `lost-done`,
`lost-queries-open`, `context-running`, `context-done`, `compare`, `data`; at 1280x720 `chat`,
`compare`, `data`.
## Fixes (audit 2-3-4)

Codex audited the rebuilt page at 1fb5f0f ([audit/step-2-3-4-audit.md](step-2-3-4-audit.md)): step 4
**FAIL** on one finding, plus a release check.

| # | Finding | Decision | Why / what I changed |
| --- | --- | --- | --- |
| 1 | The timeout banner and its screen-reader announcement tell the presenter to press R and show "Play recorded run" although no saved run exists | **ACCEPT** | It promised something that is not there. `web\index.html`: the R sentence is its own span (`#bannerReplay`). `web\app.js`: when the cutoff passes, the page looks for a saved run of the same question in the same mode (`findRecorded`, the same rule R uses). Only when one exists does the banner show "· press R to play the recorded run" and the button, and announce it; otherwise it says "Taking longer than usual" and nothing more. R itself is unchanged ("No recorded run for this question"). |
| 2 | Release check: Edge and Chrome with the real model and Wi-Fi and Ethernet off are unverified | ACCEPT (Tarek at the laptop) | Browser-level blocking is what I can do without switching adapters off. The adapters-off run is a checklist for Tarek in step 5 (`audit\step-5-build.md`, "Network-off check"). |

`tests\browser_check.py` now records the banner when it shows and asserts nothing advertises a replay:

```powershell
.\.venv\Scripts\python.exe -B tests\browser_check.py --browser edge
```

Edge 159, internet blocked, real model (this run overlapped with the full test suite, so mode 1 was
slower than usual):

| Check | Result |
| --- | --- |
| Requests not to 127.0.0.1 | 0 (the check's own example.com probe: blocked) |
| Timeout banner (cutoff 20 s, no saved run) | text "Taking longer than usual", replay offered: **false**, announcement "Taking longer than usual." |
| R with no saved run | toast "No recorded run for this question", live run kept going |
| Overflow, 1920x1080 and 1280x720 | none |
| Mode 1 page / log | 2,709 / 303 / 3,012 / 2 steps / 1 query / 124.2 s; log 2709 / 303 / 3012 / 2 / 1 / 123.87 s |
| Mode 2 page / log | 4,443 / 265 / 4,708 / 2 steps / 1 query / 107.9 s; log 4443 / 265 / 4708 / 2 / 1 / 107.88 s |

The Edge screenshots in `audit\step-4-screens\` are from this run (the timeout screenshot now shows
the banner without a replay offer). The Chrome screenshots are from the earlier run and still show
the old banner text.

Timing margin: the slowest context run in the browser checks is 114.65 s (Chrome), 5.35 s under the
120 s cutoff; step 6 decides.
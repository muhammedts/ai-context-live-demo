# Prompt for Claude Design: generic AI assistant UI

Paste the block below into Claude Design. Iterate there, then give the final HTML/CSS (or screenshots and comments) to Claude Code, which wires it to the real server.

```text
Design a single-page web UI for a local AI assistant used in a live conference demo. It must look like a normal, modern LLM chat tool (clean, neutral, trustworthy), not a branded marketing page and not a character story. Name in the header: "AI Assistant".

WHAT THE DEMO SHOWS
The same open-source model runs on the laptop and answers business questions about an Excel workbook (billing data: invoices, credit notes, bank receipts, customers). It can run read-only SQL queries on the workbook. The presenter asks the same question in two modes and the audience compares the answers:
- Mode 1 "Data only": the model sees only the data tables (cryptic column codes like INV_HDR, AMT_LC, DOC_DT).
- Mode 2 "Data + business glossary": the same, plus the company's definitions (what revenue means, fiscal quarters, which table is the official source).
The point the room should see: with the glossary the assistant gives the right number and can explain how it got it; without it, it guesses.

LAYOUT (1920x1080 projector first, must also work at 1280x720 with no overflow)
- Header: "AI Assistant" on the left. In the center or right: a segmented mode switch "Data only | Data + business glossary" (keyboard 1 and 2). Buttons: "Compare" (opens the compare panel) and "Data" (opens a read-only view of the workbook sheets as tables with sheet tabs). Small status dot "Model ready / loading / offline".
- Main: one centered conversation column, like ChatGPT or Claude. User message on the right, assistant message on the left. Each assistant message carries a small tag with the mode that produced it.
- Empty state: a short greeting line and three suggestion chips: "What was our revenue last quarter?", "How much cash did we collect last quarter?", "Which customer segment brought the most revenue last quarter?".
- Composer at the bottom: multi-line text box, Send button, Enter sends, Shift+Enter new line. Disabled while an answer is running, with a Stop button instead of Send.
- Footer line (small, muted): model name, e.g. "qwen3.5:4b · open source · runs locally · no internet".

ASSISTANT MESSAGE ANATOMY
1. A collapsible tool-use block above the answer, like other assistants show tool calls: collapsed label "Ran 3 queries" (live: "Running query 2…"). Expanded: a numbered list, each step with a plain-words summary ("Sum of AMT_LC from INV_HDR and CN_HDR, filtered on DOC_DT → 1 row"), a status (ran / failed), and on click the SQL in a monospace code block plus the small result table (max 10 rows shown).
2. The answer text, streaming word by word with a blinking cursor while streaming. Large and readable from the back of a room: at least 24px at 1920x1080.
3. A stats line under the answer: "6,753 input · 510 output · 7,263 total tokens · 3 steps · 111.6 s". Seconds counts up live while running. Numbers use tabular figures.

COMPARE PANEL
A right-side drawer (or a split view) titled "Compare", with two equal cards: "Data only" and "Data + business glossary". Each card shows that mode's last question, its answer (first 3 lines, expandable), total tokens, steps and seconds, and a small bar comparing total tokens of the two cards. This is what the presenter talks over, so it must read well on a projector. Empty card state: "No run yet in this mode".

STATES TO DESIGN (show each one)
- Empty conversation with suggestion chips.
- Running: tool block live ("Running query 2…"), answer streaming, timer counting, Stop button.
- Done: tool block collapsed, full answer, stats line.
- A failed query inside a successful run (step marked failed in red/amber, run continues).
- Error message from the server (model not running, model not installed, invalid tool reply) as an inline assistant error bubble with a short plain sentence and a Retry button. Never a spinner that hangs.
- Busy: a second question while one is running is refused: small toast "An answer is still running".
- Timeout: after the presenter's cutoff (120 s) a subtle banner "Taking longer than usual · press R to play the recorded run".
- Recorded run: when a saved real run is replayed, a clearly visible, non-dismissable label "Recorded run" on the message and in the header. It must be impossible to miss.
- Data view open (workbook sheets as tables).
- Compare panel open with both cards filled, and with one empty.

STYLE
- Neutral light theme: white/off-white background, soft grey borders, one calm accent colour (deep blue) for primary actions and the active mode; amber for warnings, red for errors. Optional dark theme variant.
- System font stack only (Segoe UI, Calibri, system-ui, sans-serif); monospace stack for SQL (Cascadia Mono, Consolas, monospace).
- Generous spacing, rounded corners, subtle shadows, no gradients-heavy hero, no illustrations, no mascots, no characters, no "new hire" or "colleague" wording, no company branding.
- Accessible contrast (WCAG AA), visible keyboard focus.

HARD CONSTRAINTS
- Exactly one HTML file plus one CSS file and one JS file, plain HTML/CSS/vanilla JavaScript. No frameworks, no build step.
- Works fully offline: no CDN links, no web fonts, no remote images or icons (inline SVG icons only).
- No invented numbers in the final design: use clearly placeholder sample data, and keep all data in one JS object so it can be replaced by live server events.
- Nothing on the page may claim more than the demo does: no fake progress bars, no fake "thinking" percentages.

DATA THE REAL SERVER SENDS (for realistic placeholders)
Server-sent events per question: text (answer chunks), step (number, plain-words summary, SQL, status, row count, result preview), tokens (input, output, total, cached, steps so far), done (final totals, seconds), error (code, message), busy. Example done values: Data only → 2,622 tokens, 2 steps; Data + business glossary → 7,263 tokens, 3 steps.
```

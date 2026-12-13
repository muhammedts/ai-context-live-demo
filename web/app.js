// Live Graduate demo page. Plain JavaScript, no libraries, no requests except to this app on 127.0.0.1.
// Every number shown comes from the server's events (tokens, steps) or from this page's own clock
// (seconds from the click to the final event). Nothing is invented and nothing moves without an event.
"use strict";

const QUESTIONS = [
  "What was our revenue last quarter?",
  "How much cash did we collect last quarter?",
  "Which customer segment brought the most revenue last quarter?",
];

const TABS = {
  lost: {
    name: "New hire",
    sub: "Gets the data sheets only",
    pic: "/assets/graduate.png",
    badge: [
      ["Systems", "Which system holds the revenue?"],
      ["Numbers", "Which amounts count, and which do not?"],
      ["Meaning", "What does “revenue” mean here?"],
      ["Access", "What may I see and use?"],
    ],
  },
  context: {
    name: "Colleague",
    sub: "Gets the data sheets plus the context sheets",
    pic: "/assets/graduate_happy.png",
    badge: [
      ["Systems", "Billing: invoices, credit notes, bank receipts"],
      ["Numbers", "Credit notes are subtracted; receipts are cash, not revenue"],
      ["Meaning", "Revenue means net invoiced sales, by document date"],
      ["Access", "Read-only queries on the workbook tables"],
    ],
  },
};

const state = { active: "lost", running: null, panels: {}, last: { lost: null, context: null } };

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function fmt(n) { return n === null || n === undefined ? "–" : Number(n).toLocaleString("en-US"); }

// ------------------------------------------------------------ build the two panels from one template
function buildPanels() {
  const tpl = document.getElementById("panel-template");
  const stage = document.getElementById("stage");
  for (const mode of ["lost", "context"]) {
    const t = TABS[mode];
    const node = tpl.content.firstElementChild.cloneNode(true);
    node.classList.add(mode);
    node.id = "panel-" + mode;
    node.setAttribute("aria-labelledby", "tab-" + mode);
    node.querySelector(".who-pic").src = t.pic;
    node.querySelector(".who-pic").alt = t.name;
    node.querySelector(".who-name").textContent = t.name;
    node.querySelector(".who-sub").textContent = t.sub;
    const badge = node.querySelector(".badge");
    for (const [k, v] of t.badge) {
      const row = el("div");
      row.append(el("dt", "", k), el("dd", "", v));
      badge.append(row);
    }
    const presets = node.querySelector(".presets");
    for (const q of QUESTIONS) {
      const b = el("button", "preset", q);
      b.type = "button";
      b.addEventListener("click", () => { p.input.value = q; ask(mode); });
      presets.append(b);
    }
    const p = {
      node,
      input: node.querySelector(".question"),
      askBtn: node.querySelector(".ask-btn"),
      answer: node.querySelector(".answer"),
      error: node.querySelector(".error"),
      runState: node.querySelector(".run-state"),
      list: node.querySelector(".did-list"),
      counters: Object.fromEntries([...node.querySelectorAll("[data-c]")].map((b) => [b.dataset.c, b])),
    };
    p.input.value = QUESTIONS[0];
    node.querySelector(".ask").addEventListener("submit", (e) => { e.preventDefault(); ask(mode); });
    resetPanel(p);
    state.panels[mode] = p;
    stage.append(node);
  }
}

function resetPanel(p) {
  p.answer.replaceChildren(el("span", "waiting", "Ask a question to start."));
  p.error.hidden = true;
  p.list.replaceChildren(el("li", "did-empty", "No queries yet."));
  p.runState.textContent = "";
  p.runState.className = "run-state";
  setCounters(p, { input: 0, output: 0, total: 0, steps: 0 });
  p.counters.seconds.textContent = "0.0";
}

function setCounters(p, c) {
  for (const k of ["input", "output", "total", "steps"]) {
    if (c[k] !== undefined) p.counters[k].textContent = fmt(c[k]);
  }
}

function showTab(mode) {
  state.active = mode;
  for (const m of ["lost", "context"]) {
    const on = m === mode;
    document.getElementById("tab-" + m).setAttribute("aria-selected", String(on));
    state.panels[m].node.hidden = !on;
  }
}

function setBusyUI(busy) {
  for (const p of Object.values(state.panels)) {
    p.askBtn.disabled = busy;
    p.node.querySelectorAll(".preset").forEach((b) => { b.disabled = busy; });
  }
}

// ------------------------------------------------------------ one question: POST /ask, read server-sent events
async function ask(mode) {
  if (state.running) return;  // one question at a time (the server also refuses a second one)
  const p = state.panels[mode];
  const question = p.input.value.trim();
  if (!question) { p.input.focus(); return; }
  resetPanel(p);
  p.list.replaceChildren();
  state.running = mode;
  setBusyUI(true);
  p.runState.textContent = "Working…";
  p.runState.className = "run-state running";
  p.answer.replaceChildren(el("span", "waiting", "Waiting for the model…"));

  const t0 = performance.now();
  const timer = setInterval(() => { p.counters.seconds.textContent = ((performance.now() - t0) / 1000).toFixed(1); }, 100);
  const run = { stepText: "", items: [], done: null, error: null, gotText: false };
  try {
    const resp = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, mode }),
    });
    if (resp.status === 422) {
      handle(p, run, { type: "error", code: "bad_request", message: "The question was not accepted (empty or longer than 500 characters)." });
    } else {
      await readEvents(resp, (ev) => handle(p, run, ev));
      if (!run.done && !run.error) {
        handle(p, run, { type: "error", code: "stream_ended", message: "The connection to the app ended before an answer arrived." });
      }
    }
  } catch (err) {
    handle(p, run, { type: "error", code: "network", message: "The local app is not reachable. Is it still running? (" + err.message + ")" });
  } finally {
    clearInterval(timer);
    const seconds = (performance.now() - t0) / 1000;
    p.counters.seconds.textContent = seconds.toFixed(1);
    state.running = null;
    setBusyUI(false);
    p.runState.className = "run-state";
    if (run.done) {
      p.runState.textContent = run.done.stop_reason === "step_limit" ? "Stopped at the step limit" : "Done";
      p.runState.title = "Server time " + run.done.seconds + " s";
      state.last[mode] = { answer: run.done.answer, total: run.done.total, steps: run.done.steps, seconds };
      updateCompare(mode);
    } else if (run.error) {
      p.runState.textContent = run.error.code === "busy" ? "Busy" : "Stopped";
    }
  }
}

async function readEvents(resp, onEvent) {
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      const data = block.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("\n");
      if (data) onEvent(JSON.parse(data));
    }
  }
}

function handle(p, run, ev) {
  switch (ev.type) {
    case "start":
      break;
    case "text":
      if (!run.gotText) { p.answer.replaceChildren(); run.gotText = true; }
      run.stepText += ev.text;
      p.answer.textContent = run.stepText;
      break;
    case "step":
      addStep(p, run, ev);
      run.stepText = "";
      run.gotText = false;
      p.answer.replaceChildren(el("span", "waiting", "Waiting for the model…"));
      break;
    case "tokens":
      setCounters(p, ev);
      break;
    case "done":
      run.done = ev;
      setCounters(p, ev);
      p.answer.textContent = ev.answer || "(The model gave no answer text.)";
      break;
    case "error":
      run.error = ev;
      setCounters(p, ev);
      p.error.textContent = ev.code === "busy"
        ? "Another question is still running. Wait for it to finish, then ask again."
        : "Stopped: " + ev.message;
      p.error.hidden = false;
      if (!run.gotText) p.answer.replaceChildren();
      break;
  }
}

function addStep(p, run, ev) {
  if (p.list.querySelector(".did-empty")) p.list.replaceChildren();
  const li = el("li", "did-item");
  const line = el("div", "did-line");
  line.append(el("span", "did-n", "#" + ev.query_no), el("span", "did-summary", ev.summary));
  const status = el("span", "did-status " + (ev.ok ? "ok" : "bad"), ev.ok ? "ran" : (ev.summary === "Query refused" ? "refused" : "failed"));
  line.append(status);
  const detail = el("div", "did-detail");
  detail.hidden = true;
  if (run.stepText.trim()) detail.append(el("div", "", "The AI wrote: " + run.stepText.trim()));
  if (ev.sql) { detail.append(el("div", "", "SQL:")); detail.append(el("pre", "", ev.sql)); }
  detail.append(el("div", "", ev.ok ? "Result:" : "Error:"));
  detail.append(el("pre", "", ev.ok ? ev.result : ev.error));
  line.addEventListener("click", () => { detail.hidden = !detail.hidden; });
  li.append(line, detail);
  p.list.append(li);
  p.list.scrollTop = p.list.scrollHeight;
}

function updateCompare(mode) {
  const card = document.getElementById("cmp-" + mode);
  const r = state.last[mode];
  card.querySelector('[data-k="answer"]').textContent = r.answer || "(no answer text)";
  card.querySelector('[data-k="answer"]').title = r.answer || "";
  card.querySelector('[data-k="total"]').textContent = fmt(r.total);
  card.querySelector('[data-k="steps"]').textContent = fmt(r.steps);
  card.querySelector('[data-k="seconds"]').textContent = r.seconds.toFixed(1);
}

// ------------------------------------------------------------ workbook view (GET /workbook)
let workbook = null;
async function openWorkbook() {
  document.getElementById("workbook").hidden = false;
  if (!workbook) {
    try {
      workbook = await (await fetch("/workbook")).json();
    } catch (err) {
      document.getElementById("wb-note").textContent = "Could not load the workbook: " + err.message;
      return;
    }
    document.getElementById("wb-title").textContent = "The workbook: " + workbook.file;
    const bar = document.getElementById("wb-sheets");
    workbook.sheets.forEach((s, i) => {
      const b = el("button", "wb-sheet" + (s.kind === "context" ? " context" : ""), s.name);
      b.type = "button";
      b.addEventListener("click", () => showSheet(i));
      bar.append(b);
    });
  }
  showSheet(0);
}

function showSheet(i) {
  const s = workbook.sheets[i];
  document.querySelectorAll(".wb-sheet").forEach((b, j) => b.classList.toggle("active", i === j));
  document.getElementById("wb-note").textContent = s.kind === "context"
    ? `Context sheet: only the Colleague tab gets this. ${s.rows.length} rows.`
    : `Data sheet: both tabs get its table name, columns and 3 sample rows, and can query it. ${s.rows.length} rows.`;
  const table = document.getElementById("wb-table");
  const head = el("tr");
  s.columns.forEach((c) => head.append(el("th", "", c)));
  const thead = el("thead");
  thead.append(head);
  const tbody = el("tbody");
  for (const r of s.rows) {
    const tr = el("tr");
    r.forEach((v) => tr.append(el("td", "", v)));
    tbody.append(tr);
  }
  table.replaceChildren(thead, tbody);
}

function closeWorkbook() { document.getElementById("workbook").hidden = true; }

// ------------------------------------------------------------ footer: model name and status (GET /health)
async function health() {
  const dot = document.getElementById("health-dot");
  const text = document.getElementById("health-text");
  try {
    const h = await (await fetch("/health")).json();
    dot.className = "status-dot " + (h.ok ? "ok" : "bad");
    text.textContent = `Model: ${h.model} (open source, local Ollama) · ${h.ok ? "ready" : h.message}`;
  } catch (err) {
    dot.className = "status-dot bad";
    text.textContent = "The local app is not reachable.";
  }
}

// ------------------------------------------------------------ keyboard: 1 and 2 switch tabs, Enter asks
document.addEventListener("keydown", (e) => {
  const modal = !document.getElementById("workbook").hidden;
  if (e.key === "Escape" && modal) { closeWorkbook(); return; }
  if (modal || e.ctrlKey || e.altKey || e.metaKey) return;
  const typing = document.activeElement && document.activeElement.classList.contains("question");
  if (!typing && (e.key === "1" || e.key === "2")) {
    e.preventDefault();
    showTab(e.key === "1" ? "lost" : "context");
  } else if (!typing && e.key === "Enter" && !(document.activeElement instanceof HTMLButtonElement)) {
    e.preventDefault();
    ask(state.active);
  }
});

document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
document.getElementById("show-workbook").addEventListener("click", openWorkbook);
document.getElementById("wb-close").addEventListener("click", closeWorkbook);
document.getElementById("workbook").addEventListener("click", (e) => { if (e.target.id === "workbook") closeWorkbook(); });

buildPanels();
showTab("lost");
health();
setInterval(health, 30000);

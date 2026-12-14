/* AI Assistant: the live page. Plain JavaScript, no framework, no remote calls.
 *
 * Built from the Claude Design source (in Git history since 14 Dec 2026), wired to the
 * local server on 127.0.0.1:
 *   GET  /health    model name and status (header dot, footer)
 *   GET  /workbook  every sheet, for the Data view
 *   GET  /recorded, /recorded/{id}  saved real runs for R (step 5)
 *   POST /ask       server-sent events: start, text, tokens, query_started, step, done | error
 *
 * 1. DEMO      settings and fixed texts only. No sample answers, no sample numbers.
 * 2. player    replays a list of saved events on a timer (used by recorded runs, step 5)
 * 3. view      builds and updates the page
 * 4. control   ask / stop / retry / recorded run / modes / panels / keys
 *
 * Every number on the page comes from the server's events, except the seconds, which are the
 * page's own stopwatch from the click to the final event. R replays only real saved runs of the
 * same question in the same mode, recorded by the server in replay\ (GET /recorded): the newest
 * one made with the current model, config, workbook and prompt, played at its recorded speed.
 * With none, R says "No recorded run for this question".
 */
(function () {
  'use strict';

  /* ======================================================================
   * 1. SETTINGS AND FIXED TEXTS
   * ==================================================================== */
  // Astra review A1/A5: fixed wording for what the parser could not establish.
  var NO_QUERY = 'No workbook query: this figure was not computed from the data';
  var NO_PERIOD = 'No period extracted — see the SQL';

  var DEMO = {
    config: {
      // Filled from GET /config (config.yaml, review item C3) before the page starts; nothing here is a default.
      model: '',
      cutoffSeconds: null,                 // stage_cutoff_seconds: after this the timeout banner appears
      replaySpeed: null,                   // recorded runs play at their recorded speed
      placeholder: ''
    },
    health: { ok: false, ollama: false, pulled: false, loaded: false },
    modes: [
      { id: 'lost', label: 'Data only', key: '1' },
      { id: 'context', label: 'Data + Context', key: '2' }
    ],
    // one short plain sentence per server error code (the server's own message is the tooltip)
    errors: {
      ollama_down: 'The model is not running. Start it on this laptop, then retry.',
      model_missing: 'The model is not installed on this laptop.',
      bad_tool_call: 'The model sent a query request that could not be read.',
      timeout: 'The model took too long, so the question was stopped.',
      bad_request: 'The question was not accepted: it is empty or longer than 500 characters.',
      network: 'The local app is not reachable. Is it still running?',
      stream_ended: 'The connection to the local app ended before an answer arrived.',
      replay_only: 'Live answers are off on this laptop right now (cloud features could not be proven off). Press R to play the recorded run.',
      recorded_unavailable: 'The recorded run could not be played: it is missing or was changed after it was saved.',
      fallback: 'Something went wrong on this laptop. Please retry.'
    },
    workbook: { file: '', sheets: [] },    // filled from GET /workbook
    recorded: []                           // real saved runs R may replay, from GET /recorded (step 5)
  };
  /* ======================================================================
   * 2. PLAYER. Replays a recorded run's events on timers; the time shown is
   *    the run's recorded time.
   * ==================================================================== */
  function play(events, opts) {
    var speed = opts.speed || 1;
    var t0 = performance.now();
    var end = events.length ? events[events.length - 1].at : 0;
    function real() { return (performance.now() - t0) / 1000; }
    var timers = events.map(function (item) {
      return setTimeout(function () {
        opts.emit(item.ev);
      }, (item.at / speed) * 1000);
    });
    return {
      cancel: function () { timers.forEach(clearTimeout); },
      seconds: function () { return Math.min(real() * speed, end); }
    };
  }

  /* ======================================================================
   * 3. VIEW
   * ==================================================================== */
  var SVG = 'http://www.w3.org/2000/svg';
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function icon(name, cls) {
    var s = document.createElementNS(SVG, 'svg');
    s.setAttribute('class', 'icon' + (cls ? ' ' + cls : ''));
    s.setAttribute('aria-hidden', 'true');
    var u = document.createElementNS(SVG, 'use');
    u.setAttribute('href', '#i-' + name);
    s.appendChild(u);
    return s;
  }
  function fmt(n) { return Number(n).toLocaleString('en-US'); }
  function modeLabel(id) {
    var m = DEMO.modes.filter(function (x) { return x.id === id; })[0];
    return m ? m.label : id;
  }
  function recordedPill(savedAt) {
    var p = el('span', 'recorded');
    if (savedAt) p.title = 'Recorded on this laptop at ' + savedAt;
    p.appendChild(icon('recorded'));
    p.appendChild(document.createTextNode('Recorded run'));
    return p;
  }

  var ui = {};
  var state = {
    mode: 'lost',
    running: null,                       // the run in progress, or null
    messages: [],                        // assistant runs and error bubbles, in order
    last: { lost: null, context: null }, // last finished run per mode, for Compare
    wide: { lost: false, context: false },
    sheet: 0,
    pinned: true,
    cutoffTimer: null,
    attempted: {},                           // the last question asked per mode (A6: an empty card says why)
    toastTimer: null,
    dataOpener: null
  };

  function pin() { if (state.pinned) ui.scroll.scrollTop = ui.scroll.scrollHeight; }
  function announce(text) { ui.live.textContent = ''; ui.live.textContent = text; }

  /* ---- the result text the server sends: "COL | COL" then one line per row, notes in ( ) ---- */
  function parseResult(text) {
    if (!text) return null;
    var lines = String(text).split('\n').filter(function (l) { return l.trim() !== ''; });
    var notes = [];
    while (lines.length && /^\(.*\)$/.test(lines[lines.length - 1].trim())) notes.unshift(lines.pop().trim());
    if (!lines.length) return notes.length ? { columns: [], rows: [], notes: notes } : null;
    var split = function (l) { return l.split(' | '); };
    return { columns: split(lines[0]), rows: lines.slice(1).map(split), notes: notes };
  }
  function isNumeric(v) { return /^-?[\d,]+(\.\d+)?$/.test(String(v).trim()); }

  function buildTable(columns, rows, cls, label) {
    var table = el('table', 'grid' + (cls ? ' ' + cls : ''));
    if (label) { var cap = el('caption', 'sr-only', label); table.appendChild(cap); }
    var numeric = columns.map(function (_, c) {
      return rows.length > 0 && rows.every(function (r) { return r[c] == null || r[c] === '' || isNumeric(r[c]); });
    });
    var thead = el('thead'), htr = el('tr');
    columns.forEach(function (c, i) {
      var th = el('th', numeric[i] ? 'num' : '', c);
      th.scope = 'col';
      htr.appendChild(th);
    });
    thead.appendChild(htr); table.appendChild(thead);
    var tbody = el('tbody');
    rows.forEach(function (r) {
      var tr = el('tr');
      columns.forEach(function (_, i) { tr.appendChild(el('td', numeric[i] ? 'num' : '', r[i] == null ? '' : r[i])); });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    var wrap = el('div', 'table-wrap');
    wrap.appendChild(table);
    return wrap;
  }

  /* ---- user message ---- */
  function addUser(text) {
    ui.empty.hidden = true;
    var n = el('div', 'msg msg--user', text);
    ui.thread.appendChild(n);
    return n;
  }

  /* ---- assistant message ---- */
  function createRun(question, mode, recorded, savedAt) {
    var m = {
      kind: 'run', question: question, mode: mode, recorded: !!recorded, savedAt: savedAt || null,
      status: 'running', steps: [], textByStep: {}, answer: '', tokens: null, modelSteps: 0, seconds: 0,
      toolOpen: true, source: null, timer: null
    };
    m.userNode = addUser(question);
    var art = el('article', 'msg msg--bot');
    var tags = el('div', 'msg__tags');
    var tag = el('span', 'tag', modeLabel(mode));
    tag.dataset.mode = mode;
    tags.appendChild(tag);
    if (m.recorded) tags.appendChild(recordedPill(m.savedAt));
    art.appendChild(tags);

    var tool = el('div', 'tool');
    var head = el('button', 'tool__head');
    head.type = 'button';
    head.appendChild(icon('chevron', 'chev'));
    head.appendChild(icon('db', 'icon--db'));
    var label = el('span', 'tool__label');
    var dot = el('span', 'live-dot');
    dot.setAttribute('aria-hidden', 'true');
    head.appendChild(label); head.appendChild(dot);
    head.appendChild(el('span', 'tool__hint', 'read-only SQL'));
    var list = el('ol', 'tool__list');
    head.addEventListener('click', function () { m.toolOpen = !m.toolOpen; renderTool(m); });
    tool.appendChild(head); tool.appendChild(list);
    art.appendChild(tool);

    var answer = el('div', 'answer');
    var answerText = el('span');
    var cursor = el('span', 'cursor');
    cursor.setAttribute('aria-hidden', 'true');
    answer.appendChild(answerText); answer.appendChild(cursor);
    art.appendChild(answer);
    var stats = el('div', 'stats');
    art.appendChild(stats);

    m.node = art; m.tool = tool; m.toolHead = head; m.toolLabel = label; m.liveDot = dot; m.list = list;
    m.answerText = answerText; m.cursor = cursor; m.stats = stats; m.pendingRow = null;
    ui.thread.appendChild(art);
    state.messages.push(m);
    renderRun(m);
    updateRecordedBadge();
    return m;
  }

  function stepRow(n, summary, pillClass, pillText) {
    var li = el('li', 'step');
    var head = el('button', 'step__head');
    head.type = 'button';
    head.appendChild(el('span', 'step__num', String(n)));
    head.appendChild(el('span', 'step__summary', summary));
    head.appendChild(el('span', 'pill ' + pillClass, pillText));
    li.appendChild(head);
    return { li: li, head: head };
  }

  function addStep(m, ev) {
    var n = m.steps.length + 1;
    // The query's own date filters and tables, from the server's parser (R1). A recording made before R1
    // has neither field: then nothing is claimed about it.
    var known = Array.isArray(ev.tables) && Array.isArray(ev.periods);
    var periods = known ? ev.periods : [];
    var complete = known && ev.periods_complete !== false;
    var row = stepRow(n, (ev.summary || 'Query ' + n) + (periods.length ? ' · ' + periods.join('; ') : '') +
                      (known && !complete ? (periods.length ? ' · other date conditions: see the SQL' : ' · ' + NO_PERIOD) : '') +
                      (known && (ev.filters || []).length ? ' · where ' + ev.filters.join(' and ') : ''),
                      ev.ok ? 'pill--ran' : 'pill--failed', ev.ok ? 'ran' : 'failed');
    row.head.appendChild(icon('chevron', 'chev step__chev'));
    row.head.setAttribute('aria-expanded', 'false');
    var body = el('div', 'step__body');
    body.hidden = true;
    if (ev.sql) body.appendChild(el('pre', 'sql', ev.sql));
    if (!ev.ok) {
      var err = el('div', 'step__error');
      err.appendChild(icon('alert'));
      var line = el('span');
      line.appendChild(document.createTextNode('Query failed: '));
      line.appendChild(el('code', '', ev.error || 'no details'));
      line.appendChild(document.createTextNode(' · the run continued'));
      err.appendChild(line);
      body.appendChild(err);
    } else {
      var res = parseResult(ev.result);
      if (res && res.columns.length) {
        body.appendChild(buildTable(res.columns, res.rows.slice(0, 10), '', 'Result of query ' + n));
        var notes = res.notes.slice();
        if (res.rows.length > 10) notes.unshift('First 10 rows shown');
        if (notes.length) body.appendChild(el('div', 'step__note', notes.join(' ')));
      } else if (res) {
        body.appendChild(el('div', 'step__note', res.notes.join(' ')));
      }
    }
    row.head.addEventListener('click', function () {
      body.hidden = !body.hidden;
      row.head.setAttribute('aria-expanded', String(!body.hidden));
    });
    row.li.appendChild(body);
    var step = { ok: !!ev.ok, li: row.li, head: row.head, body: body, known: known,
                 tables: known ? ev.tables : [], periods: periods, complete: complete,
                 calculation: typeof ev.calculation === 'string' ? ev.calculation : null,
                 filters: Array.isArray(ev.filters) ? ev.filters : [] };
    m.steps.push(step);
    if (m.pendingRow) m.list.insertBefore(row.li, m.pendingRow); else m.list.appendChild(row.li);
    return step;
  }

  // True between the server's query_started event and the step event with that query's result.
  function queryPending(m) {
    return m.status === 'running' && m.queryRunning != null;
  }

  function renderTool(m) {
    var n = m.steps.length, running = m.status === 'running', pending = queryPending(m);
    var failed = m.steps.filter(function (s) { return !s.ok; }).length;
    m.tool.hidden = n === 0 && !running && m.status !== 'done';   // a finished run always says how many ran (A1)
    m.toolLabel.textContent = pending ? 'Running query ' + m.queryRunning + '…'
      : n === 0 ? (running ? 'No queries yet' : 'Ran 0 queries')
      : 'Ran ' + n + (n === 1 ? ' query' : ' queries') + (failed ? ' · ' + failed + ' failed' : '');
    m.liveDot.hidden = !running;
    m.toolHead.setAttribute('aria-expanded', String(m.toolOpen));
    m.list.hidden = !m.toolOpen;
    if (running && !m.pendingRow) {
      var row = stepRow(n + 1, 'Working on the next step…', 'pill--running', 'running');
      row.head.disabled = true;
      m.pendingRow = row.li;
      m.list.appendChild(row.li);
    } else if (running) {
      m.pendingRow.querySelector('.step__num').textContent = String(n + 1);
    } else if (m.pendingRow) {
      m.pendingRow.remove();
      m.pendingRow = null;
    }
  }

  function currentText(m) {
    if (m.status === 'done') return m.answer;
    var best = '';                                       // words of the latest step that has any
    Object.keys(m.textByStep).map(Number).sort(function (x, y) { return x - y; }).forEach(function (k) {
      if (String(m.textByStep[k]).trim()) best = m.textByStep[k];
    });
    return best;
  }
  // The model writes a little Markdown: `code` and **bold**. Shown as such, built from text nodes only
  // (never innerHTML), so nothing in an answer can become markup.
  function setRichText(node, text) {
    node.textContent = '';
    String(text).split(/(`[^`\n]+`|\*\*[^*\s][^*\n]*\*\*)/).forEach(function (part) {
      if (!part) return;
      if (part.length > 2 && part[0] === '`' && part[part.length - 1] === '`') node.appendChild(el('code', null, part.slice(1, -1)));
      else if (part.length > 4 && part.slice(0, 2) === '**' && part.slice(-2) === '**') node.appendChild(el('strong', null, part.slice(2, -2)));
      else node.appendChild(document.createTextNode(part));
    });
  }
  function renderAnswer(m) {
    setRichText(m.answerText, currentText(m));
    m.answerText.classList.toggle('answer--none', !!m.noAnswer);
    m.cursor.hidden = m.status !== 'running';
  }
  // How a run ended, when it did not end with a complete answer (stop_reason from the server).
  var STOP_LABELS = { output_limit: 'Cut at output limit', step_limit: 'Step limit reached' };
  function renderStats(m) {
    var parts = [];
    if (m.status === 'stopped') parts.push('Stopped');
    if (m.status === 'done' && STOP_LABELS[m.stopReason]) parts.push(STOP_LABELS[m.stopReason]);
    // New tokens (not served from the prompt cache) stay in the logs and reports, not on screen (R7).
    if (m.tokens && m.tokens.total) {
      parts.push(fmt(m.tokens.input) + ' input', fmt(m.tokens.output) + ' output',
                 fmt(m.tokens.total) + ' total tokens');
    }
    if (m.modelSteps) parts.push(m.modelSteps + (m.modelSteps === 1 ? ' step' : ' steps'));
    parts.push(m.seconds.toFixed(1) + ' s');
    m.stats.textContent = parts.join(' · ');
  }
  // A1 (Astra review): an answer with no successful workbook query says so, persistently, live and replay.
  function renderNoQuery(m) {
    var show = m.status === 'done' && !!m.noQuery;
    if (show && !m.noQueryNode) {
      m.noQueryNode = el('div', 'noquery', NO_QUERY);
      m.noQueryNode.setAttribute('role', 'note');
      m.node.insertBefore(m.noQueryNode, m.answerText.parentNode);
    }
    if (m.noQueryNode) m.noQueryNode.hidden = !show;
  }
  function renderRun(m) { renderTool(m); renderNoQuery(m); renderAnswer(m); renderStats(m); pin(); }

  /* ---- error bubble ---- */
  function addError(m, ev) {
    var wrap = el('div', 'msg msg--bot');
    var tags = el('div', 'msg__tags');
    var tag = el('span', 'tag', modeLabel(m.mode));
    tag.dataset.mode = m.mode;
    tags.appendChild(tag);
    wrap.appendChild(tags);
    var box = el('div', 'msg--error');
    box.setAttribute('role', 'alert');
    box.appendChild(icon('alert'));
    var text = el('div', 'msg--error__text');
    var sentence = DEMO.errors[ev.code] || DEMO.errors.fallback;
    text.appendChild(el('div', 'msg--error__line', sentence));
    var code = el('div', 'msg--error__code', ev.code || 'error');
    if (ev.message) code.title = ev.message;
    text.appendChild(code);
    box.appendChild(text);
    var retry = el('button', 'btn btn--retry');
    retry.type = 'button';
    retry.appendChild(icon('retry'));
    retry.appendChild(document.createTextNode('Retry'));
    var record = { kind: 'error', node: wrap, userNode: m.userNode, question: m.question, mode: m.mode };
    retry.addEventListener('click', function () {
      if (state.running) { toast('An answer is still running'); return; }
      removeMessage(record);
      ask(record.question, { mode: record.mode });
    });
    box.appendChild(retry);
    wrap.appendChild(box);
    m.node.replaceWith(wrap);
    state.messages[state.messages.indexOf(m)] = record;
    updateRecordedBadge();
    pin();                                               // role="alert" announces the sentence
    return record;
  }

  function removeMessage(rec) {
    if (rec.node) rec.node.remove();
    if (rec.userNode) rec.userNode.remove();
    var i = state.messages.indexOf(rec);
    if (i >= 0) state.messages.splice(i, 1);
    ui.empty.hidden = state.messages.length > 0;
    updateRecordedBadge();
  }

  /* ---- header pieces ---- */
  function updateRecordedBadge() {
    var last = state.messages[state.messages.length - 1];
    var on = !!(last && last.kind === 'run' && last.recorded);
    ui.recordedBadge.hidden = !on;
    ui.top.classList.toggle('top--recorded', on);
  }
  function setHealth(h) {
    DEMO.health = h || {};
    // A9: "ready" only once both modes are warmed; a loaded model that is not warmed says "loaded".
    var s = h && h.ok ? (h.warmed === false ? 'loaded' : 'ready')
      : (h && h.replay_only ? 'replay only' : (h && h.ollama && h.pulled ? 'loading' : 'offline'));
    ui.status.dataset.state = s;
    ui.statusText.textContent = s;                       // the markup supplies the word "Model"
    if (h && h.model) { DEMO.config.model = h.model; ui.modelName.textContent = h.model; }
    ui.status.title = (h && h.message) || '';
  }
  function setMode(id) {
    state.mode = id;
    Array.prototype.forEach.call(ui.modeSwitch.querySelectorAll('.seg__btn'), function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.mode === id));
    });
    setReplayBtn();
  }
  // The header's Play recording button: enabled when this browser holds a recorded run for the mode
  // and no recorded run is already playing.
  function setReplayBtn() {
    if (!ui.replayBtn) return;
    var mode = replayMode();
    var have = (DEMO.recorded || []).some(function (r) { return r.mode === mode && r.events; });
    var playing = !!(state.running && state.running.recorded);
    ui.replayBtn.disabled = !have || playing;
    ui.replayBtn.title = playing ? 'A recorded run is playing'
      : have ? 'Play the recorded run (Alt+R)' : 'No recorded run loaded for ' + modeLabel(mode);
  }
  function replayMode() {
    var t = recordedTarget();
    return t ? t.mode : state.mode;
  }
  function setComposer() {
    var busy = !!state.running;
    if (busy && document.activeElement === ui.question) ui.question.blur();   // so 1, 2 and R work during a run
    ui.question.disabled = busy;
    ui.question.placeholder = busy ? 'An answer is running…' : DEMO.config.placeholder;
    ui.sendBtn.hidden = busy;
    ui.stopBtn.hidden = !busy;
    ui.composerBox.classList.toggle('composer__box--busy', busy);
    setReplayBtn();
  }
  function toast(text, sticky) {
    ui.toastText.textContent = text;
    ui.toast.hidden = false;
    announce(text);
    clearTimeout(state.toastTimer);
    if (!sticky) state.toastTimer = setTimeout(function () { ui.toast.hidden = true; }, 2600);
  }
  function setTheme(name) {
    document.documentElement.dataset.theme = name;
    ui.themeBtn.setAttribute('aria-label', name === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
  }

  /* ---- Compare ---- */
  function unique(lists) {
    var out = [];
    lists.forEach(function (l) { (l || []).forEach(function (x) { if (out.indexOf(x) < 0) out.push(x); }); });
    return out;
  }
  function renderCompare() {
    ui.cards.textContent = '';
    // A6: two cards for two different questions are flagged, never silently compared.
    var a = state.last.lost, b = state.last.context;
    if (!ui.mismatch) {
      ui.mismatch = el('div', 'compare__mismatch',
        'These two cards answer different questions. Ask the same question in both modes to compare them.');
      ui.mismatch.setAttribute('role', 'note');
      ui.cards.parentNode.insertBefore(ui.mismatch, ui.cards);
    }
    ui.mismatch.hidden = !(a && b && normQuestion(a.question) !== normQuestion(b.question));
    var top = Math.max(1, state.last.lost ? state.last.lost.total : 0, state.last.context ? state.last.context.total : 0);
    DEMO.modes.forEach(function (mode) {
      var r = state.last[mode.id];
      var card = el('section', 'card');
      card.dataset.mode = mode.id;
      var head = el('div', 'card__head');
      var sw = el('span', 'card__swatch');
      sw.setAttribute('aria-hidden', 'true');
      head.appendChild(sw);
      head.appendChild(el('h3', '', mode.label));
      if (r && r.recorded) head.appendChild(recordedPill(r.savedAt));
      card.appendChild(head);
      if (!r) {
        card.appendChild(el('div', 'card__empty', state.attempted[mode.id]
          ? 'No answer yet for the last question asked in this mode' : 'No run yet in this mode'));
        ui.cards.appendChild(card);
        return;
      }
      card.appendChild(el('div', 'card__question', r.question));
      var ans = el('div', 'card__answer');
      setRichText(ans, r.answer);
      var more = el('button', 'card__more');
      more.type = 'button';
      function sync() {
        var wide = state.wide[mode.id];
        ans.classList.toggle('card__answer--clamped', !wide);
        more.textContent = wide ? 'Show less' : 'Show full answer';
        more.setAttribute('aria-expanded', String(wide));
      }
      more.addEventListener('click', function () { state.wide[mode.id] = !state.wide[mode.id]; sync(); });
      sync();
      card.appendChild(ans); card.appendChild(more);
      if (r.noQuery) {                                   // A1: as prominent as the answer it qualifies
        var why = [];
        if (r.failedQueries) why.push(r.failedQueries + ' failed ' + (r.failedQueries === 1 ? 'query' : 'queries'));
        if (r.noTableQueries) why.push(r.noTableQueries + (r.noTableQueries === 1 ? ' query' : ' queries') + ' read no table');
        var nq = el('div', 'noquery', NO_QUERY + ' (' + (why.length ? why.join(', ') : 'ran 0 queries') + ')');
        nq.setAttribute('role', 'note');
        card.appendChild(nq);
      }
      // What the answer rests on, from the run's own SQL (R1, Astra A4/A5): only what the parser is sure of.
      var facts = el('dl', 'card__facts');
      var period = r.noQuery ? 'none: no query ran successfully'
        : !r.known ? 'not in this recording: see the SQL'
        : r.periods.length ? r.periods.join('; ') + (r.complete ? '' : ' · and other date conditions: see the SQL')
        : NO_PERIOD;
      var rows = [];
      if (!r.noQuery && r.calcKnown && r.calculations.length) rows.push(['Calculation', r.calculations.join('; ')]);
      rows.push(['Tables and date filters', r.noQuery ? 'none: no query ran successfully'
        : !r.known ? period : (r.tables.length ? r.tables.join(', ') : 'no table') + ' · ' + period]);
      if (!r.noQuery && r.known && r.filters.length) rows.push(['Other filters', r.filters.join(' and ')]);
      rows.forEach(function (f) {
        facts.appendChild(el('dt', null, f[0]));
        facts.appendChild(el('dd', null, f[1]));
      });
      card.appendChild(facts);
      var nums = el('div', 'card__nums');
      var blocks = [[fmt(r.total), 'total tokens']];
      blocks.push([String(r.steps), r.steps === 1 ? 'step' : 'steps'], [r.seconds.toFixed(1), 'seconds']);
      blocks.forEach(function (p) {
        var b = el('div', 'num-block');
        b.appendChild(el('span', 'num-block__value', p[0]));
        b.appendChild(el('span', 'num-block__label', p[1]));
        nums.appendChild(b);
      });
      card.appendChild(nums);
      var bar = el('div', 'bar');
      bar.setAttribute('role', 'img');
      bar.setAttribute('aria-label', fmt(r.total) + ' total tokens');
      var fill = el('div', 'bar__fill');
      fill.style.width = (100 * r.total / top).toFixed(1) + '%';
      bar.appendChild(fill);
      card.appendChild(bar);
      ui.cards.appendChild(card);
      // hide the toggle when the whole answer already fits in three lines
      if (!ui.compare.hidden && !state.wide[mode.id]) more.hidden = ans.scrollHeight <= ans.clientHeight + 2;
    });
  }
  function setCompare(open) {
    ui.compare.hidden = !open;
    ui.compareBtn.setAttribute('aria-pressed', String(open));
    if (open) renderCompare();
    pin();
  }

  /* ---- Data view ---- */
  function renderSheet() {
    var sheets = DEMO.workbook.sheets || [];
    if (state.sheet >= sheets.length) state.sheet = 0;
    ui.dataFile.textContent = DEMO.workbook.file || '';
    ui.sheetTabs.textContent = '';
    sheets.forEach(function (sh, i) {
      var tab = el('button', 'tab', sh.name);
      tab.type = 'button';
      tab.setAttribute('role', 'tab');
      tab.id = 'tab-' + i;
      tab.setAttribute('aria-selected', String(i === state.sheet));
      tab.setAttribute('aria-controls', 'sheetPanel');
      tab.tabIndex = i === state.sheet ? 0 : -1;
      if (sh.kind === 'context') tab.appendChild(el('span', 'tab__kind', 'context'));
      tab.addEventListener('click', function () { state.sheet = i; renderSheet(); $('tab-' + i).focus(); });
      ui.sheetTabs.appendChild(tab);
    });
    ui.sheetPanel.textContent = '';
    if (state.sheetShown !== state.sheet) { ui.sheetPanel.scrollTop = 0; ui.sheetPanel.scrollLeft = 0; state.sheetShown = state.sheet; }
    var sh = sheets[state.sheet];
    if (!sh) { ui.sheetFoot.textContent = 'No sheets to show'; return; }
    ui.sheetPanel.setAttribute('aria-labelledby', 'tab-' + state.sheet);
    var wrap = buildTable(sh.columns, sh.rows, 'grid--sheet', 'Sheet ' + sh.name);
    wrap.className = '';
    ui.sheetPanel.appendChild(wrap);
    ui.sheetFoot.textContent = sh.rows.length + (sh.rows.length === 1 ? ' row' : ' rows') +
      (sh.kind === 'context' ? ' · context sheet: only "Data + Context" receives it' : ' · data sheet: both modes can query it') +
      ' · the assistant can only read, never change';
  }
  function setData(open) {
    if (open === !ui.dataOverlay.hidden) return;
    ui.dataOverlay.hidden = !open;
    if (open) {
      state.dataOpener = document.activeElement;
      renderSheet();
      ui.dataClose.focus();
    } else if (state.dataOpener && state.dataOpener.focus) {
      state.dataOpener.focus();
    }
  }

  // Prompt view (R6): each mode's exact system prompt, fetched from the server, which builds it with
  // the same function the question loop uses. Nothing here is written by the page.
  function setPrompt(open) {
    if (open === !ui.promptOverlay.hidden) return;
    ui.promptOverlay.hidden = !open;
    if (!open) { if (state.promptOpener && state.promptOpener.focus) state.promptOpener.focus(); return; }
    state.promptOpener = document.activeElement;
    ui.promptPanel.textContent = 'Loading…';
    ui.promptClose.focus();
    fetch('/prompts').then(function (r) {
      return r.json().then(function (body) { if (!r.ok) throw new Error(body && body.error || ('HTTP ' + r.status)); return body; });
    }).then(function (body) {
      ui.promptPanel.textContent = '';
      body.modes.forEach(function (p) {
        var col = el('div', 'prompts__col');
        var tag = el('span', 'tag', modeLabel(p.mode));
        tag.dataset.mode = p.mode;
        col.appendChild(tag);
        col.appendChild(el('div', 'prompts__meta', p.system.length.toLocaleString('en-US') + ' characters'));
        var pre = el('pre', null, p.system);
        pre.tabIndex = 0;
        pre.dataset.mode = p.mode;
        col.appendChild(pre);
        ui.promptPanel.appendChild(col);
      });
    }).catch(function (err) { ui.promptPanel.textContent = 'The prompts could not be read: ' + (err && err.message || err); });
  }

  /* ======================================================================
   * 4. CONTROL
   * ==================================================================== */
  // One entry point for every server event of a run.
  function handleEvent(m, ev) {
    if (!m || m.status !== 'running') return;
    switch (ev.type) {
      case 'start':
        if (ev.model) ui.modelName.textContent = ev.model;
        break;
      case 'text':
        m.textByStep[ev.step] = (m.textByStep[ev.step] || '') + ev.text;
        renderTool(m); renderAnswer(m);
        break;
      case 'tokens':
        m.tokens = { input: ev.input, output: ev.output, total: ev.total, cached: ev.cached, new: ev.new };
        m.modelSteps = ev.steps;
        if (m.source) m.seconds = m.source.seconds();            // the page's stopwatch, as everywhere
        renderTool(m); renderStats(m);
        break;
      case 'query_started':
        m.queryRunning = ev.query_no;
        renderTool(m);
        break;
      case 'step':
        m.queryRunning = null;
        addStep(m, ev);
        renderTool(m);
        break;
      case 'done':
        finish(m, ev);
        return;
      case 'error':
        if (ev.code === 'busy') {
          if (state.last[m.mode] === null && m.prevLast) state.last[m.mode] = m.prevLast;   // the run never started
          if (!ui.compare.hidden) renderCompare();
          endRun(m); m.status = 'replaced'; removeMessage(m); toast('An answer is still running');
          if (!ui.question.value) { ui.question.value = m.question; autoGrow(); }   // the typed question is not lost
          return;
        }
        if (ev.code === 'cancelled') { markStopped(m); return; }
        endRun(m);
        if (ev.code === 'ollama_down' || ev.code === 'model_missing') refreshHealth();
        addError(m, ev);
        return;
    }
    pin();
  }

  function endRun(m) {
    if (m.source) m.source.cancel();
    clearInterval(m.timer);
    clearTimeout(state.cutoffTimer);
    ui.banner.hidden = true;
    if (state.running === m) state.running = null;
    setComposer();
  }

  function finish(m, ev) {
    m.status = 'done';
    m.answer = String(ev.answer || '').trim();
    m.noAnswer = !m.answer;
    if (m.noAnswer) m.answer = 'The model returned no answer.';
    m.tokens = { input: ev.input, output: ev.output, total: ev.total, cached: ev.cached, new: ev.new };
    m.modelSteps = ev.steps;
    m.stopReason = ev.stop_reason || 'answer';
    // A8: once done, the final figure is the server's own seconds for the run (the stopwatch runs until then).
    m.seconds = typeof ev.seconds === 'number' ? ev.seconds : (m.source ? m.source.seconds() : m.seconds);
    m.serverSeconds = ev.seconds;
    m.toolOpen = false;
    endRun(m);
    if (ui.status.dataset.state !== 'ready') refreshHealth();   // an answer arrived: ask the server again
    // A1: only a query that ran AND read a workbook table backs a figure. An empty list proves nothing,
    // and SELECT 1250000 * 1.08 reads no data. (A recording made before R1 has no table list: trusted.)
    var ran = m.steps.filter(function (s) { return s.ok && (!s.known || s.tables.length > 0); });
    m.noQuery = ran.length === 0;
    m.failedQueries = m.steps.filter(function (s) { return !s.ok; }).length;
    m.noTableQueries = m.steps.length - ran.length - m.failedQueries;
    state.last[m.mode] = { question: m.question, answer: m.answer, total: ev.total || 0,
      noQuery: m.noQuery, failedQueries: m.failedQueries, noTableQueries: m.noTableQueries,
      known: ran.length > 0 && ran.every(function (s) { return s.known; }),
      complete: ran.length > 0 && ran.every(function (s) { return s.complete; }),
      calculations: unique(ran.map(function (s) { return s.calculation ? [s.calculation] : []; })),
      calcKnown: ran.length > 0 && ran.every(function (s) { return !!s.calculation; }),
      filters: unique(ran.map(function (s) { return s.filters; })),
      tables: unique(ran.map(function (s) { return s.tables; })),
      periods: unique(ran.map(function (s) { return s.periods; })), steps: ev.steps || 0, seconds: m.seconds,
      recorded: m.recorded, savedAt: m.savedAt };
    renderRun(m);
    if (!ui.compare.hidden) renderCompare();
    announce('Answer ready');
    if (!m.recorded) loadRecorded();                     // the server just saved this run
  }

  function markStopped(m) {
    m.status = 'stopped';
    endRun(m);
    renderRun(m);
  }

  function startTimer(m) {
    m.timer = setInterval(function () {
      if (m.status !== 'running' || !m.source) return;
      m.seconds = m.source.seconds();
      renderStats(m);
    }, 100);
  }

  // A recorded run (step 5): its saved real events replayed at the recorded speed.
  function startRecorded(m, events) {
    return play(events, { speed: DEMO.config.replaySpeed, emit: function (ev) { handleEvent(m, ev); } });
  }

  // A live run: POST /ask and read the server-sent events. Returns { cancel, seconds }:
  // cancel aborts the request (the server then stops the model), seconds is the page's stopwatch.
  function startLive(m) {
    var t0 = performance.now();
    var controller = new AbortController();
    var emit = function (ev) { handleEvent(m, ev); };
    var source = {
      cancel: function () { controller.abort(); },
      seconds: function () { return (performance.now() - t0) / 1000; }
    };
    fetch('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: m.question, mode: m.mode }),
      signal: controller.signal
    }).then(function (resp) {
      if (resp.status === 422) {
        emit({ type: 'error', code: 'bad_request', message: 'HTTP 422 from /ask' });
        return null;
      }
      return readEvents(resp, emit);
    }).then(function () {
      if (m.status === 'running') emit({ type: 'error', code: 'stream_ended', message: 'the event stream ended without a final event' });
    }).catch(function (err) {
      if (controller.signal.aborted) return;            // Stop, a busy reply or a recorded run took over
      emit({ type: 'error', code: 'network', message: String(err && err.message || err) });
    });
    return source;
  }

  function readEvents(resp, onEvent) {
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buf = '';
    function pump() {
      return reader.read().then(function (r) {
        if (r.done) return;
        buf += decoder.decode(r.value, { stream: true }).replace(/\r\n/g, '\n');
        var i;
        while ((i = buf.indexOf('\n\n')) >= 0) {
          var block = buf.slice(0, i);
          buf = buf.slice(i + 2);
          var data = block.split('\n').filter(function (l) { return l.indexOf('data: ') === 0; })
            .map(function (l) { return l.slice(6); }).join('\n');
          if (data) onEvent(JSON.parse(data));
        }
        return pump();
      });
    }
    return pump();
  }

  function refreshHealth() {
    return fetch('/health').then(function (r) { return r.json(); })
      .then(setHealth)
      .catch(function () { setHealth({ ok: false, ollama: false, pulled: false, loaded: false, message: 'The local app is not reachable.' }); });
  }
  function loadWorkbook() {
    return fetch('/workbook').then(function (r) { return r.json(); })
      .then(function (w) { DEMO.workbook = w; if (!ui.dataOverlay.hidden) renderSheet(); })
      .catch(function () { ui.sheetFoot.textContent = 'Could not load the workbook from the local app.'; });
  }

  function ask(text, opts) {
    var question = (text || '').trim();
    if (!question) return;
    if (state.running) { toast('An answer is still running'); return; }
    var mode = (opts && opts.mode) || state.mode;
    state.pinned = true;
    hidePicker();
    var m = createRun(question, mode, false);
    state.running = m;
    m.prevLast = state.last[mode];
    state.last[mode] = null;                 // A6: this side's Compare card never shows the previous answer
    state.attempted[mode] = question;
    if (!ui.compare.hidden) renderCompare();
    state.lastAsked = question;              // Arrow Up in an empty box brings it back (same words, other mode)
    ui.question.value = '';
    autoGrow();
    setComposer();
    m.source = startLive(m);
    startTimer(m);
    clearTimeout(state.cutoffTimer);
    state.cutoffTimer = setTimeout(function () {
      if (state.running !== m) return;
      // Offer the recording only when a real saved run exists for this question in this mode.
      var rec = findRecorded(m.mode, m.question);
      var canReplay = !!(rec && rec.events);                // only what this browser holds (A3)
      ui.bannerReplay.hidden = !canReplay;
      ui.playRecordedBtn.hidden = !canReplay;
      ui.banner.hidden = false;
      announce(canReplay ? 'Reminder: this is taking a while. Press R to play the recorded run.' : 'Reminder: this is taking a while.');
    }, DEMO.config.cutoffSeconds * 1000);
  }

  function stop() {
    if (state.running) markStopped(state.running);
  }

  // Tarek types the question on stage, so R matches through trivial typing differences only:
  // case, surrounding or repeated spaces, trailing punctuation, straight or curly apostrophes.
  // Any other difference in wording does not match (no fuzzy matching). Same rule: app\replay.py.
  function normQuestion(q) {
    return String(q || '').replace(/[\u2018\u2019\u02bc\u0060\u00b4]/g, "'").replace(/\s+/g, ' ').trim()
      .replace(/[\s?.!,;:\u061f\u2026]+$/, '').toLowerCase();
  }
  function sameQuestion(a, b) {
    return normQuestion(a) === normQuestion(b);
  }
  // The newest saved run for this question in this mode, or undefined.
  function findRecorded(mode, question) {
    return (DEMO.recorded || []).filter(function (r) {
      return r.mode === mode && sameQuestion(r.question, question);
    })[0];
  }
  // What R would replace: the run in progress, or the last message when it is an error or a stopped run.
  function recordedTarget() {
    if (state.running) return state.running.recorded ? null : state.running;
    var last = state.messages[state.messages.length - 1];
    if (last && (last.kind === 'error' || (last.kind === 'run' && last.status === 'stopped' && !last.recorded))) return last;
    return null;
  }
  // R: replace that message with the saved run for the same question in the same mode.
  function playRecorded() {
    var target = recordedTarget();
    if (!target) return;
    var rec = findRecorded(target.mode, target.question);
    if (!rec) { showPicker(target.mode); return; }
    startReplay(target, rec);
  }

  // Play recording from any state (header button, banner button, Alt+R; 14 Dec 2026, Tarek: R went to
  // the text box). During a live answer, or on an error or stopped run, it replaces that message with the
  // recorded run of the same question in the same mode, as R does (the server cancels the live run).
  // Otherwise (empty page, or after an answer) it plays the recorded run of the last question asked in the
  // current mode, or lists this mode's recorded questions when there is none.
  function playAny() {
    var target = recordedTarget();
    if (state.running && !target) return;               // a recorded run is already playing
    if (target) { playRecorded(); return; }
    var rec = state.lastAsked && findRecorded(state.mode, state.lastAsked);
    if (rec && rec.events) { startReplay(null, rec); return; }
    showPicker(state.mode);
  }

  // No recorded run for the typed question: list this mode's recorded questions to click (R3b, Tarek
  // 14 Dec 2026). The chosen replay shows its own recorded question, never the typed one.
  function showPicker(mode) {
    var seen = {}, recs = (DEMO.recorded || []).filter(function (r) {
      var k = normQuestion(r.question);
      if (r.mode !== mode || seen[k]) return false;
      seen[k] = true;
      return true;
    });
    if (!recs.length) { toast('No recorded run loaded for ' + modeLabel(mode)); return; }
    ui.toast.hidden = true;
    ui.picker.textContent = '';
    ui.picker.appendChild(el('div', 'picker__title', (recordedTarget() || state.lastAsked ? 'No recorded run for this question. ' : '') + 'Recorded in ' + modeLabel(mode) + ':'));
    recs.forEach(function (rec) {
      var b = el('button', 'picker__item', rec.question);
      b.type = 'button';
      b.addEventListener('click', function () {
        hidePicker();
        var t = recordedTarget();
        if (state.running && !t) return;                 // a recorded run is already playing
        startReplay(t, rec);
      });
      ui.picker.appendChild(b);
    });
    ui.picker.hidden = false;
    announce('No recorded run for this question. Pick a recorded question.');
    ui.picker.querySelector('button').focus();
  }
  function hidePicker() { ui.picker.hidden = true; ui.picker.textContent = ''; }

  function startReplay(target, rec) {
    hidePicker();
    // A3: never stop a live run for a take this browser does not already hold.
    if (target && target.kind === 'run' && target.status === 'running' && !rec.events) {
      toast('That recorded run is not loaded in this browser');
      return;
    }
    if (target) {
      // Ending the live run aborts its request; the server then cancels the model (step 5).
      if (target.kind === 'run') { endRun(target); target.status = 'replaced'; }
      removeMessage(target);
    }
    state.pinned = true;
    var m = createRun(rec.question, rec.mode, true, rec.saved_at);
    state.running = m;
    setComposer();
    if (rec.events) {                                    // loaded at start (R4c)
      m.source = startRecorded(m, rec.events);
      startTimer(m);
      return;
    }
    var cancelled = false;                               // not loaded yet: fetch it now
    m.source = { cancel: function () { cancelled = true; }, seconds: function () { return 0; } };
    fetch('/recorded/' + encodeURIComponent(rec.id)).then(function (r) {
      return r.json().then(function (body) {
        if (!r.ok) throw new Error(body && body.error || ('HTTP ' + r.status));
        return body;
      });
    }).then(function (record) {
      if (cancelled || m.status !== 'running') return;
      rec.events = record.events;
      m.source = startRecorded(m, record.events);
      startTimer(m);
    }).catch(function (err) {
      if (cancelled || m.status !== 'running') return;
      handleEvent(m, { type: 'error', code: 'recorded_unavailable', message: String(err && err.message || err) });
    });
  }

  // The saved runs R may replay: real runs the server recorded with this model, config,
  // workbook and prompt (GET /recorded marks them "current"), newest first.
  // A take the page can play: its events end with a complete answer (Astra review A3/A11).
  function playable(events) {
    var last = Array.isArray(events) && events.length ? events[events.length - 1] : null;
    return !!(last && last.ev && last.ev.type === 'done' && last.ev.stop_reason === 'answer' && String(last.ev.answer || '').trim());
  }
  // R4c + Astra A3: load the take R plays for each question and mode (the server's selection: pinned,
  // else newest complete) into memory now. The browser keeps every take it has verified, by id, so a
  // later failed refresh never takes away what already works; the header counts what the BROWSER holds.
  function loadRecorded() {
    DEMO.cache = DEMO.cache || {};
    return fetch('/recorded').then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (body) {
      var runs = (body.runs || []).filter(function (x) { return x.ok && x.current && x.selected; });
      return Promise.all(runs.map(function (rec) {
        if (DEMO.cache[rec.id]) { rec.events = DEMO.cache[rec.id]; return null; }
        return fetch('/recorded/' + encodeURIComponent(rec.id)).then(function (r) {
          return r.ok ? r.json() : null;
        }).then(function (record) {
          if (record && playable(record.events)) { DEMO.cache[rec.id] = record.events; rec.events = record.events; }
        }).catch(function () {});
      })).then(function () {
        var failed = 0;
        var kept = runs.map(function (rec) {
          if (rec.events) return rec;
          failed++;
          // keep the take this browser already plays for that question and mode until the new one loads
          return (DEMO.recorded || []).filter(function (old) {
            return old.events && old.mode === rec.mode && sameQuestion(old.question, rec.question);
          })[0] || null;
        }).filter(Boolean);
        DEMO.recorded = kept;
        DEMO.selected = runs;
        DEMO.coverage = body.coverage || null;
        DEMO.replayFailed = failed ? failed + (failed === 1 ? ' recording' : ' recordings') + ' could not be downloaded' : '';
        setReplayNote();
      });
    }).catch(function (e) {
      DEMO.replayFailed = 'the last download of the recordings failed (' + (e && e.message || 'network') + ')';
      setReplayNote();                                   // DEMO.recorded and the cache stay as they were
    });
  }
  // The fallback needs one complete take per rehearsal question per mode, loaded in this browser.
  // Short of that, the header says so, so the presenter knows R may play nothing.
  function setReplayNote() {
    setReplayBtn();
    var cov = DEMO.coverage;
    // Short in the header (it must never cover the mode switch); the detail is the tooltip.
    var short = '', detail = '';
    var ids = cov && Array.isArray(cov.ids) ? cov.ids : [];
    // a question and mode counts when this browser holds a playable take for it (the selected one, or the
    // one it kept because the selected one failed to download)
    var held = ids.filter(function (id) {
      var sel = (DEMO.selected || []).filter(function (r) { return r.id === id; })[0];
      return !!sel && (DEMO.recorded || []).some(function (r) {
        return r.events && r.mode === sel.mode && sameQuestion(r.question, sel.question);
      });
    }).length;
    if (!cov) { short = 'No replay'; detail = 'The recordings could not be read' + (DEMO.replayFailed ? ': ' + DEMO.replayFailed : '') + '.'; }
    else if (cov.error) { short = 'Replay: config'; detail = 'Replay not ready: ' + cov.error; }
    else if (!cov.expected || held < cov.expected) {
      short = 'Replay ' + held + ' of ' + cov.expected;          // short: it must never cover the mode switch
      detail = 'Replay not ready: ' + held + ' of ' + cov.expected + ' recorded takes loaded in this browser (' + cov.ready + ' on the server, ' + (cov.pinned || 0) + ' pinned)'
        + ((cov.missing || []).length ? '. Missing: ' + cov.missing.map(function (x) { return x.mode + ': ' + x.question; }).join('; ') : '')
        + ((cov.invalid || []).length ? '. Unreadable: ' + cov.invalid.map(function (x) { return x.id; }).join(', ') : '')
        + (DEMO.replayFailed ? '. Also: ' + DEMO.replayFailed : '');
    } else if (DEMO.replayFailed) {
      short = 'Replay: refresh failed';
      detail = 'All ' + held + ' takes are loaded in this browser; ' + DEMO.replayFailed + '.';
    }
    ui.replayNote.textContent = short;
    ui.replayNote.title = detail;
    ui.replayNote.hidden = !short;
  }


  function autoGrow() {
    var q = ui.question;
    q.style.height = 'auto';
    q.style.height = q.scrollHeight + 'px';
  }

  function isTyping(t) {
    return !!t && !t.disabled && (t.tagName === 'TEXTAREA' || t.tagName === 'INPUT' || t.isContentEditable);
  }

  function onKey(e) {
    var dataOpen = !ui.dataOverlay.hidden;
    if (e.key === 'Escape') {
      // The open dialog first: the picker sits under the Data and Prompt overlays.
      if (!ui.promptOverlay.hidden) { setPrompt(false); e.preventDefault(); }
      else if (dataOpen) { setData(false); e.preventDefault(); }
      else if (!ui.picker.hidden) { hidePicker(); e.preventDefault(); }
      else if (!ui.compare.hidden) { setCompare(false); e.preventDefault(); }
      return;
    }
    if (!ui.promptOverlay.hidden) {
      if (e.key === 'Tab') trapTab(e, ui.promptDialog);
      return;
    }
    if (dataOpen) {
      if (e.key === 'Tab') trapTab(e, ui.dataDialog);
      if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && e.target.getAttribute && e.target.getAttribute('role') === 'tab') {
        var n = DEMO.workbook.sheets.length;
        state.sheet = (state.sheet + (e.key === 'ArrowRight' ? 1 : n - 1)) % n;
        renderSheet();
        $('tab-' + state.sheet).focus();
        e.preventDefault();
      }
      return;
    }
    if (e.ctrlKey || e.metaKey) return;
    // Alt+R plays a recording from anywhere, also while typing (never Ctrl+R: that reloads the page).
    if (e.altKey && !e.shiftKey && (e.code === 'KeyR' || e.key === 'r' || e.key === 'R')) {
      playAny();
      e.preventDefault();
      return;
    }
    // Plain R in the composer: it plays only when the box is empty and a live answer is running or the
    // reminder is shown; otherwise it types an R as usual.
    if (!e.altKey && !e.shiftKey && e.target === ui.question && (e.key === 'r' || e.key === 'R') && !ui.question.value &&
        ((state.running && !state.running.recorded) || !ui.banner.hidden)) {
      playRecorded();
      e.preventDefault();
      return;
    }
    // Alt+1 / Alt+2 switch mode from anywhere; plain 1, 2 and R only when not typing.
    if (!e.altKey && isTyping(e.target)) return;
    if (e.key === '1' || e.key === '2') {
      setMode(DEMO.modes[Number(e.key) - 1].id);
      e.preventDefault();
    } else if (!e.altKey && (e.key === 'r' || e.key === 'R') && recordedTarget()) {
      playRecorded();
      e.preventDefault();
    } else if (!e.altKey && e.key.length === 1 && e.target === document.body && !ui.question.disabled) {
      ui.question.focus();                               // start typing anywhere: the key lands in the composer
    }
  }

  function trapTab(e, dialog) {
    var items = dialog.querySelectorAll('button:not([disabled]), [tabindex="0"]');
    if (!items.length) return;
    var first = items[0], lastItem = items[items.length - 1];
    if (!dialog.contains(document.activeElement)) { first.focus(); e.preventDefault(); }
    else if (e.shiftKey && document.activeElement === first) { lastItem.focus(); e.preventDefault(); }
    else if (!e.shiftKey && document.activeElement === lastItem) { first.focus(); e.preventDefault(); }
  }

  /* ======================================================================
   * Start
   * ==================================================================== */
  function init() {
    ['top', 'recordedBadge', 'replayNote', 'modeSwitch', 'status', 'statusText', 'compareBtn', 'dataBtn', 'promptBtn', 'promptOverlay', 'promptDialog', 'promptClose', 'promptPanel', 'themeBtn', 'scroll', 'thread',
      'empty', 'toast', 'toastText', 'composer', 'composerBox', 'question', 'sendBtn', 'stopBtn', 'modelName',
      'picker', 'compare', 'compareClose', 'cards', 'dataOverlay', 'dataDialog', 'dataFile', 'dataClose', 'sheetTabs',
      'sheetPanel', 'sheetFoot', 'live', 'playRecordedBtn', 'replayBtn'].forEach(function (id) { ui[id] = $(id); });
    ui.banner = $('timeoutBanner');
    ui.bannerReplay = $('bannerReplay');

    var params = new URLSearchParams(location.search);
    if (params.get('theme') === 'dark') setTheme('dark');
    if (Number(params.get('cutoff')) > 0) DEMO.config.cutoffSeconds = Number(params.get('cutoff'));

    ui.modelName.textContent = 'Local model';
    setHealth(DEMO.health);
    setMode(params.get('mode') === 'context' ? 'context' : 'lost');
    refreshHealth();
    var healthTick = 0;                                  // every 5 s until the model is ready, then every 30 s
    setInterval(function () { if (ui.status.dataset.state !== 'ready' || ++healthTick % 6 === 0) refreshHealth(); }, 5000);
    loadWorkbook();
    loadRecorded();

    ui.modeSwitch.addEventListener('click', function (e) {
      var b = e.target.closest('.seg__btn');
      if (b) setMode(b.dataset.mode);
    });
    ui.compareBtn.addEventListener('click', function () { setCompare(ui.compare.hidden); });
    ui.compareClose.addEventListener('click', function () { setCompare(false); ui.compareBtn.focus(); });
    ui.dataBtn.addEventListener('click', function () { setData(true); });
    ui.promptBtn.addEventListener('click', function () { setPrompt(true); });
    ui.promptClose.addEventListener('click', function () { setPrompt(false); });
    ui.promptOverlay.addEventListener('mousedown', function (e) { if (e.target === ui.promptOverlay) setPrompt(false); });
    ui.dataClose.addEventListener('click', function () { setData(false); });
    ui.dataOverlay.addEventListener('mousedown', function (e) { if (e.target === ui.dataOverlay) setData(false); });
    ui.themeBtn.addEventListener('click', function () {
      setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    });
    ui.playRecordedBtn.addEventListener('click', playAny);
    ui.replayBtn.addEventListener('click', playAny);
    ui.stopBtn.addEventListener('click', stop);
    ui.composer.addEventListener('submit', function (e) { e.preventDefault(); ask(ui.question.value); });
    ui.question.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(ui.question.value); }
      else if (e.key === 'ArrowUp' && !ui.question.value && state.lastAsked) {
        e.preventDefault();
        ui.question.value = state.lastAsked;
        autoGrow();
        ui.question.setSelectionRange(ui.question.value.length, ui.question.value.length);
      }
    });
    ui.question.addEventListener('input', autoGrow);
    ui.scroll.addEventListener('scroll', function () {
      state.pinned = ui.scroll.scrollHeight - ui.scroll.scrollTop - ui.scroll.clientHeight < 80;
    });
    document.addEventListener('keydown', onKey);

    setComposer();
    pin();
  }

  // Hooks for the checks: they read state, and call loadRecorded and playRecorded.
  window.AssistantUI = {
    DEMO: DEMO,
    state: state,
    loadRecorded: loadRecorded,
    normQuestion: normQuestion,
    setRichText: setRichText,
    playRecorded: playRecorded
  };

  // The page starts once it has the settings from config.yaml (GET /config); the page and the API
  // come from the same local server, so a failure is retried until it answers.
  function applyConfig(cfg) {
    DEMO.config.model = cfg.model;
    DEMO.config.cutoffSeconds = cfg.cutoff_seconds;
    DEMO.config.replaySpeed = cfg.replay_speed;
    DEMO.config.placeholder = cfg.placeholder;
    cfg.modes.forEach(function (m) {
      DEMO.modes.forEach(function (d) { if (d.id === m.id) d.label = m.label; });
      var btn = document.querySelector('.seg__btn[data-mode="' + m.id + '"]');
      if (btn && btn.firstChild && btn.firstChild.nodeType === 3) btn.firstChild.nodeValue = m.label + ' ';
    });
  }
  var started = false;
  function blockEarlySubmit(e) { if (!started) e.preventDefault(); }   // no native form reload before init()
  function start() {
    fetch('/config').then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (cfg) {
        if (started) return;
        started = true;
        applyConfig(cfg);
        init();
      })
      .catch(function (err) {
        var st = document.getElementById('statusText');
        if (st) st.textContent = 'settings not loaded (' + err.message + '), retrying';
        setTimeout(start, 1000);
      });
  }
  function boot() {
    var form = document.getElementById('composer');
    if (form) form.addEventListener('submit', blockEarlySubmit);
    start();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();

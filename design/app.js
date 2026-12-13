/* AI Assistant: plain JavaScript, no framework, no network calls.
 *
 * 1. DEMO      every value the page shows (placeholder sample data, one object)
 * 2. player    replays a list of server-shaped events on a timer
 * 3. view      builds and updates the page
 * 4. control   ask / stop / retry / recorded run / modes / panels / keys
 * 5. states    ?state=... opens one designed state as a still
 *
 * To go live: in startSource, replace the sample player with the real request and pass
 * each server event to handleEvent(m, event), then call AssistantUI.setSample('answers', false).
 * Call AssistantUI.setHealth and AssistantUI.setWorkbook with the /health and /workbook
 * replies, and AssistantUI.setRecorded with the saved real runs that R may replay.
 * The footer keeps saying "sample data" until all three are replaced.
 */
(function () {
  'use strict';

  /* ======================================================================
   * 1. DATA. Everything below is PLACEHOLDER SAMPLE DATA, not real results.
   *    Event shapes match the server: start, text, tokens, step, done, error.
   * ==================================================================== */
  var MODEL = 'qwen3.5:4b';
  var Q1 = 'What was our revenue last quarter?';

  // text events, one word at a time, between two points on the run's timeline (seconds)
  function words(step, from, to, text) {
    var parts = text.match(/\S+\s*/g) || [];
    return parts.map(function (w, i) {
      return { at: from + (to - from) * (i / Math.max(1, parts.length - 1)), ev: { type: 'text', step: step, text: w } };
    });
  }
  function sampleRows(fn) {
    var out = [];
    for (var i = 1; i <= 10; i++) out.push(fn(i));
    return out;
  }
  function pad(n, len) { return String(n).padStart(len, '0'); }
  function money(n) { return n.toLocaleString('en-US') + '.00'; }

  var ANSWER_CONTEXT = 'Revenue last quarter was 1,234,567.00 in local currency.\n\nHow I got it: the glossary defines revenue as invoiced amounts minus credit notes, and names INV_HDR and CN_HDR as the official source. Last quarter is the last closed fiscal quarter, so I summed AMT_LC for documents with DOC_DT inside that quarter.';
  var ANSWER_LOST = 'Revenue last quarter was about 1,111,111.00.\n\nI could not find a definition of revenue or of the quarter, so I assumed the last three calendar months and added up AMT_LC in INV_HDR. Credit notes may not be included.';
  var ANSWER_FAILED = 'Revenue last quarter was 1,234,567.00 in local currency.\n\nOne query failed because I used a column name that does not exist. I corrected it and summed AMT_LC from INV_HDR and CN_HDR, the official source in the glossary.';
  var SQL_SUM = 'SELECT SUM(AMT_LC) AS NET_REVENUE_LC, COUNT(*) AS DOC_COUNT\nFROM (SELECT AMT_LC, DOC_DT FROM INV_HDR\n      UNION ALL\n      SELECT -AMT_LC, DOC_DT FROM CN_HDR)\nWHERE DOC_DT BETWEEN DATE \'2026-07-01\' AND DATE \'2026-09-30\'';
  var STEP_SUM = { type: 'step', sql: SQL_SUM, summary: 'Sum of AMT_LC from INV_HDR and CN_HDR, filtered on DOC_DT → 1 row', ok: true, error: null, result: 'NET_REVENUE_LC | DOC_COUNT\n1,234,567.00 | 1,100', seconds: 0.02 };

  var DEMO = {
    // which parts are still placeholders; the footer says "sample data" while any is true
    sample: { workbook: true, answers: true, recorded: true },
    config: {
      model: MODEL,
      cutoffSeconds: 120,                  // presenter's cutoff: after this the timeout banner appears
      sampleSpeed: 14,                     // sample runs play this much faster than their timeline
      replaySpeed: 14                      // recorded runs replay this much faster than they were recorded
    },
    health: { ok: true, ollama: true, pulled: true, loaded: true },   // shape of GET /health
    modes: [
      { id: 'lost', label: 'Data only', key: '1' },
      { id: 'context', label: 'Data + business glossary', key: '2' }
    ],
    questions: [
      Q1,
      'How much cash did we collect last quarter?',
      'Which customer segment brought the most revenue last quarter?'
    ],
    // one short plain sentence per server error code
    errors: {
      ollama_down: 'The model is not running. Start it on this laptop, then retry.',
      model_missing: 'The model is not installed on this laptop.',
      bad_tool_call: 'The model sent a query request that could not be read.',
      timeout: 'The model took too long, so the question was stopped.',
      fallback: 'Something went wrong on this laptop. Please retry.'
    },
    // shape of GET /workbook
    workbook: {
      file: 'billing_sample.xlsx',
      sheets: [
        { name: 'INV_HDR', kind: 'data', columns: ['INV_NO', 'CUST_ID', 'DOC_DT', 'AMT_LC', 'CCY', 'STAT'],
          rows: sampleRows(function (i) { return ['INV-' + pad(i, 4), 'C-' + pad(i, 3), '2026-07-' + pad(i, 2), money(i * 1000), 'LC', 'P']; }) },
        { name: 'CN_HDR', kind: 'data', columns: ['CN_NO', 'INV_NO', 'CUST_ID', 'DOC_DT', 'AMT_LC', 'RSN_CD'],
          rows: sampleRows(function (i) { return ['CN-' + pad(i, 4), 'INV-' + pad(i, 4), 'C-' + pad(i, 3), '2026-08-' + pad(i, 2), money(i * 100), 'R' + pad(i, 2)]; }) },
        { name: 'BNK_RCPT', kind: 'data', columns: ['RCPT_NO', 'CUST_ID', 'VAL_DT', 'AMT_LC', 'BNK_REF', 'ALLOC_INV'],
          rows: sampleRows(function (i) { return ['RC-' + pad(i, 4), 'C-' + pad(i, 3), '2026-09-' + pad(i, 2), money(i * 900), 'REF-' + pad(i, 5), 'INV-' + pad(i, 4)]; }) },
        { name: 'CUST_MST', kind: 'data', columns: ['CUST_ID', 'CUST_NM', 'SEG_CD', 'CTRY', 'PAY_TERM', 'ACT_FLG'],
          rows: sampleRows(function (i) { return ['C-' + pad(i, 3), 'Customer ' + i, 'SEG-' + ((i % 3) + 1), 'XX', 'N30', 'Y']; }) },
        { name: 'GLOSSARY', kind: 'context', columns: ['TERM', 'DEFINITION'],
          rows: [['Revenue', '[definition from the company glossary]'], ['Fiscal quarter', '[definition from the company glossary]'], ['Official source', '[definition from the company glossary]']] }
      ]
    },
    // Sample runs: { at: seconds on the run's timeline, ev: one server event }
    runs: {
      lost: [
        { at: 0, ev: { type: 'start', mode: 'lost', model: MODEL, question: Q1, step_limit: 6 } },
        { at: 14.0, ev: { type: 'tokens', input: 1180, output: 46, total: 1226, cached: null, steps: 1, seconds: 14.0 } },
        { at: 14.1, ev: { type: 'step', step: 1, query_no: 1, ok: true, error: null, seconds: 0.01,
            sql: 'SELECT SUM(AMT_LC) AS TOTAL_LC, COUNT(*) AS ROW_COUNT\nFROM INV_HDR\nWHERE DOC_DT >= DATE \'2026-07-15\'',
            summary: 'Sum of AMT_LC from INV_HDR, filtered on DOC_DT → 1 row', result: 'TOTAL_LC | ROW_COUNT\n1,111,111.00 | 900' } }
      ].concat(words(2, 20, 38, ANSWER_LOST), [
        { at: 38.3, ev: { type: 'tokens', input: 2410, output: 212, total: 2622, cached: null, steps: 2, seconds: 38.3 } },
        { at: 38.4, ev: { type: 'done', mode: 'lost', model: MODEL, answer: ANSWER_LOST, stop_reason: 'answer', queries: 1, input: 2410, output: 212, total: 2622, cached: null, steps: 2, seconds: 38.4 } }
      ]),
      context: [
        { at: 0, ev: { type: 'start', mode: 'context', model: MODEL, question: Q1, step_limit: 6 } }
      ].concat(words(1, 4, 12, 'Last quarter is the last closed fiscal quarter. I am checking which dates the invoices cover.'), [
        { at: 28.4, ev: { type: 'tokens', input: 2104, output: 44, total: 2148, cached: null, steps: 1, seconds: 28.4 } },
        { at: 28.5, ev: { type: 'step', step: 1, query_no: 1, ok: true, error: null, seconds: 0.01,
            sql: 'SELECT MIN(DOC_DT) AS FIRST_DT, MAX(DOC_DT) AS LAST_DT\nFROM INV_HDR',
            summary: 'Earliest and latest DOC_DT in INV_HDR → 1 row', result: 'FIRST_DT | LAST_DT\n2026-01-01 | 2026-09-30' } },
        { at: 61.0, ev: { type: 'tokens', input: 4352, output: 92, total: 4444, cached: null, steps: 2, seconds: 61.0 } },
        { at: 61.1, ev: Object.assign({ step: 2, query_no: 2 }, STEP_SUM) }
      ], words(3, 70, 110, ANSWER_CONTEXT), [
        { at: 111.5, ev: { type: 'tokens', input: 6753, output: 510, total: 7263, cached: null, steps: 3, seconds: 111.5 } },
        { at: 111.6, ev: { type: 'done', mode: 'context', model: MODEL, answer: ANSWER_CONTEXT, stop_reason: 'answer', queries: 2, input: 6753, output: 510, total: 7263, cached: null, steps: 3, seconds: 111.6 } }
      ]),
      // a failed query inside a successful run
      failedQuery: [
        { at: 0, ev: { type: 'start', mode: 'context', model: MODEL, question: Q1, step_limit: 6 } },
        { at: 28.4, ev: { type: 'tokens', input: 2104, output: 44, total: 2148, cached: null, steps: 1, seconds: 28.4 } },
        { at: 28.5, ev: { type: 'step', step: 1, query_no: 1, ok: false, seconds: 0.01,
            sql: 'SELECT SUM(AMT) AS REVENUE\nFROM INV_HDR\nWHERE DOC_DT BETWEEN DATE \'2026-07-01\' AND DATE \'2026-09-30\'',
            summary: 'Sum of AMT from INV_HDR, filtered on DOC_DT', error: 'column "AMT" does not exist', result: 'Query failed: column "AMT" does not exist' } },
        { at: 61.0, ev: { type: 'tokens', input: 4352, output: 92, total: 4444, cached: null, steps: 2, seconds: 61.0 } },
        { at: 61.1, ev: Object.assign({ step: 2, query_no: 2 }, STEP_SUM) }
      ].concat(words(3, 70, 110, ANSWER_FAILED), [
        { at: 111.5, ev: { type: 'tokens', input: 6753, output: 510, total: 7263, cached: null, steps: 3, seconds: 111.5 } },
        { at: 111.6, ev: { type: 'done', mode: 'context', model: MODEL, answer: ANSWER_FAILED, stop_reason: 'answer', queries: 2, input: 6753, output: 510, total: 7263, cached: null, steps: 3, seconds: 111.6 } }
      ])
    },
    // saved runs that R may replay: [{ mode, question, events }], filled in below
    recorded: [],
    // server error events, as sent
    errorEvents: [
      { type: 'error', code: 'ollama_down', message: 'Ollama is not running at http://127.0.0.1:11434. Start Ollama and ask again.' },
      { type: 'error', code: 'model_missing', message: 'model qwen3.5:4b is not pulled' },
      { type: 'error', code: 'bad_tool_call', message: 'the model\'s reply could not be read as a tool call' }
    ]
  };

  // R replays a saved run only for the same question in the same mode.
  DEMO.recorded = [
    { mode: 'lost', question: Q1, events: DEMO.runs.lost },
    { mode: 'context', question: Q1, events: DEMO.runs.context }
  ];

  // sample run for a question that has no sample answer
  function fallbackRun(question, mode) {
    var text = '[Sample answer. Connect the live server to answer this question.]';
    return [
      { at: 0, ev: { type: 'start', mode: mode, model: MODEL, question: question, step_limit: 6 } }
    ].concat(words(1, 6, 14, text), [
      { at: 14.2, ev: { type: 'done', mode: mode, model: MODEL, answer: text, stop_reason: 'answer', queries: 0, input: 0, output: 0, total: 0, cached: null, steps: 0, seconds: 14.2 } }
    ]);
  }

  /* ======================================================================
   * 2. PLAYER. Replays events on timers. clock "real": the page's own
   *    stopwatch is the time shown. clock "recorded": the run's recorded
   *    time is shown.
   * ==================================================================== */
  function play(events, opts) {
    var speed = opts.speed || 1;
    var t0 = performance.now();
    var end = events.length ? events[events.length - 1].at : 0;
    function real() { return (performance.now() - t0) / 1000; }
    var timers = events.map(function (item) {
      return setTimeout(function () {
        var ev = item.ev;
        if (opts.clock === 'real' && typeof ev.seconds === 'number' && ev.type !== 'step') {
          ev = Object.assign({}, ev, { seconds: real() });
        }
        opts.emit(ev);
      }, (item.at / speed) * 1000);
    });
    return {
      cancel: function () { timers.forEach(clearTimeout); },
      seconds: function () { return opts.clock === 'recorded' ? Math.min(real() * speed, end) : real(); }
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
  function recordedPill() {
    var p = el('span', 'recorded');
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
  function createRun(question, mode, recorded) {
    var m = {
      kind: 'run', question: question, mode: mode, recorded: !!recorded,
      status: 'running', steps: [], textByStep: {}, answer: '', tokens: null, modelSteps: 0, seconds: 0,
      toolOpen: true, source: null, timer: null
    };
    m.userNode = addUser(question);
    var art = el('article', 'msg msg--bot');
    var tags = el('div', 'msg__tags');
    var tag = el('span', 'tag', modeLabel(mode));
    tag.dataset.mode = mode;
    tags.appendChild(tag);
    if (m.recorded) tags.appendChild(recordedPill());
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
    var row = stepRow(n, ev.summary || 'Query ' + n, ev.ok ? 'pill--ran' : 'pill--failed', ev.ok ? 'ran' : 'failed');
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
    var step = { ok: !!ev.ok, li: row.li, head: row.head, body: body };
    m.steps.push(step);
    if (m.pendingRow) m.list.insertBefore(row.li, m.pendingRow); else m.list.appendChild(row.li);
    return step;
  }

  // True while the current model step has produced no words yet. The server sends no
  // "query started" event, so this is the page's best signal that a query is on its way.
  function queryPending(m) {
    return m.status === 'running' && !String(m.textByStep[m.modelSteps + 1] || '').trim();
  }

  function renderTool(m) {
    var n = m.steps.length, running = m.status === 'running', pending = queryPending(m);
    var failed = m.steps.filter(function (s) { return !s.ok; }).length;
    m.tool.hidden = n === 0 && !running;                 // shown for the whole run, so nothing jumps
    m.toolLabel.textContent = pending ? 'Running query ' + (n + 1) + '…'
      : n === 0 ? 'No queries yet'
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
  function renderAnswer(m) {
    m.answerText.textContent = currentText(m);
    m.answerText.classList.toggle('answer--none', !!m.noAnswer);
    m.cursor.hidden = m.status !== 'running';
  }
  function renderStats(m) {
    var parts = [];
    if (m.status === 'stopped') parts.push('Stopped');
    if (m.tokens && m.tokens.total) {
      parts.push(fmt(m.tokens.input) + ' input', fmt(m.tokens.output) + ' output', fmt(m.tokens.total) + ' total tokens');
    }
    if (m.modelSteps) parts.push(m.modelSteps + (m.modelSteps === 1 ? ' step' : ' steps'));
    parts.push(m.seconds.toFixed(1) + ' s');
    m.stats.textContent = parts.join(' · ');
  }
  function renderRun(m) { renderTool(m); renderAnswer(m); renderStats(m); pin(); }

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
    var s = h && h.ok ? 'ready' : (h && h.ollama && h.pulled ? 'loading' : 'offline');
    ui.status.dataset.state = s;
    ui.statusText.textContent = s;                       // the markup supplies the word "Model"
    if (h && h.model) { DEMO.config.model = h.model; ui.modelName.textContent = h.model; }
  }
  function setMode(id) {
    state.mode = id;
    Array.prototype.forEach.call(ui.modeSwitch.querySelectorAll('.seg__btn'), function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.mode === id));
    });
  }
  function setComposer() {
    var busy = !!state.running;
    if (busy && document.activeElement === ui.question) ui.question.blur();   // so 1, 2 and R work during a run
    ui.question.disabled = busy;
    ui.question.placeholder = busy ? 'An answer is running…' : 'Ask about invoices, credit notes, bank receipts or customers';
    ui.sendBtn.hidden = busy;
    ui.stopBtn.hidden = !busy;
    ui.composerBox.classList.toggle('composer__box--busy', busy);
  }
  function toast(text, sticky) {
    ui.toastText.textContent = text;
    ui.toast.hidden = false;
    announce(text);
    clearTimeout(state.toastTimer);
    if (!sticky) state.toastTimer = setTimeout(function () { ui.toast.hidden = true; }, 2600);
  }
  function syncSample() {
    var s = DEMO.sample;
    ui.sampleNote.hidden = !(s.workbook || s.answers || s.recorded);
  }
  function setTheme(name) {
    document.documentElement.dataset.theme = name;
    ui.themeBtn.setAttribute('aria-label', name === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
  }

  /* ---- Compare ---- */
  function renderCompare() {
    ui.cards.textContent = '';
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
      if (r && r.recorded) head.appendChild(recordedPill());
      card.appendChild(head);
      if (!r) {
        card.appendChild(el('div', 'card__empty', 'No run yet in this mode'));
        ui.cards.appendChild(card);
        return;
      }
      card.appendChild(el('div', 'card__question', r.question));
      var ans = el('div', 'card__answer', r.answer);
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
      var nums = el('div', 'card__nums');
      [[fmt(r.total), 'total tokens'], [String(r.steps), r.steps === 1 ? 'step' : 'steps'], [r.seconds.toFixed(1), 'seconds']].forEach(function (p) {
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
      if (sh.kind === 'context') tab.appendChild(el('span', 'tab__kind', 'glossary'));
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
      (DEMO.sample.workbook ? ' · placeholder sample data' : '') + ' · the assistant can only read, never change';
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
        m.tokens = { input: ev.input, output: ev.output, total: ev.total, cached: ev.cached };
        m.modelSteps = ev.steps;
        if (typeof ev.seconds === 'number') m.seconds = ev.seconds;
        renderTool(m); renderStats(m);
        break;
      case 'step':
        addStep(m, ev);
        renderTool(m);
        break;
      case 'done':
        finish(m, ev);
        return;
      case 'error':
        if (ev.code === 'busy') { endRun(m); m.status = 'replaced'; removeMessage(m); toast('An answer is still running'); return; }
        if (ev.code === 'cancelled') { markStopped(m); return; }
        endRun(m);
        if (ev.code === 'ollama_down' || ev.code === 'model_missing') {
          setHealth({ ok: false, ollama: ev.code !== 'ollama_down', pulled: false, loaded: false });
        }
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
    m.tokens = { input: ev.input, output: ev.output, total: ev.total, cached: ev.cached };
    m.modelSteps = ev.steps;
    m.seconds = typeof ev.seconds === 'number' ? ev.seconds : m.seconds;
    m.toolOpen = false;
    endRun(m);
    if (ui.status.dataset.state !== 'ready') setHealth({ ok: true, ollama: true, pulled: true, loaded: true });   // an answer arrived, so the model is up
    state.last[m.mode] = { question: m.question, answer: m.answer, total: ev.total || 0, steps: ev.steps || 0, seconds: m.seconds, recorded: m.recorded };
    renderRun(m);
    if (!ui.compare.hidden) renderCompare();
    announce('Answer ready');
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

  // Where a run's events come from. Sample: the player. Live: POST /ask and read the event stream,
  // then return { cancel: abort the request, seconds: stopwatch since the request started }.
  function startSource(m, events, clock) {
    var cfg = DEMO.config;
    return play(events, {
      speed: clock === 'recorded' ? cfg.replaySpeed : cfg.sampleSpeed,
      clock: clock,
      emit: function (ev) { handleEvent(m, ev); }
    });
  }

  function ask(text, opts) {
    var question = (text || '').trim();
    if (!question) return;
    if (state.running) { toast('An answer is still running'); return; }
    var mode = (opts && opts.mode) || state.mode;
    state.pinned = true;
    var m = createRun(question, mode, false);
    state.running = m;
    ui.question.value = '';
    autoGrow();
    setComposer();
    var events = question === Q1 ? DEMO.runs[mode] : fallbackRun(question, mode);
    m.source = startSource(m, events, 'real');
    startTimer(m);
    clearTimeout(state.cutoffTimer);
    state.cutoffTimer = setTimeout(function () {
      if (state.running !== m) return;
      ui.banner.hidden = false;
      announce('Taking longer than usual. Press R to play the recorded run.');
    }, DEMO.config.cutoffSeconds * 1000);
  }

  function stop() {
    if (state.running) markStopped(state.running);
  }

  function sameQuestion(a, b) {
    var norm = function (q) { return String(q || '').trim().replace(/\s+/g, ' ').toLowerCase(); };
    return norm(a) === norm(b);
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
    var rec = (DEMO.recorded || []).filter(function (r) {
      return r.mode === target.mode && sameQuestion(r.question, target.question);
    })[0];
    if (!rec) { toast('No recorded run for this question'); return; }
    if (target.kind === 'run') { endRun(target); target.status = 'replaced'; }
    removeMessage(target);
    state.pinned = true;
    var m = createRun(rec.question, rec.mode, true);
    state.running = m;
    setComposer();
    m.source = startSource(m, rec.events, 'recorded');
    startTimer(m);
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
      if (dataOpen) { setData(false); e.preventDefault(); }
      else if (!ui.compare.hidden) { setCompare(false); e.preventDefault(); }
      return;
    }
    if (dataOpen) {
      if (e.key === 'Tab') trapTab(e);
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

  function trapTab(e) {
    var items = ui.dataDialog.querySelectorAll('button:not([disabled]), [tabindex="0"]');
    if (!items.length) return;
    var first = items[0], lastItem = items[items.length - 1];
    if (!ui.dataDialog.contains(document.activeElement)) { first.focus(); e.preventDefault(); }
    else if (e.shiftKey && document.activeElement === first) { lastItem.focus(); e.preventDefault(); }
    else if (!e.shiftKey && document.activeElement === lastItem) { first.focus(); e.preventDefault(); }
  }

  /* ======================================================================
   * 5. STATES. index.html?state=running (and so on) opens one designed
   *    state as a still, built by feeding sample events to handleEvent.
   * ==================================================================== */
  function feed(question, mode, events, opts) {
    opts = opts || {};
    var m = createRun(question, mode, !!opts.recorded);
    state.running = m;
    events.forEach(function (item, i) {
      if (opts.upTo == null || i < opts.upTo) handleEvent(m, item.ev);
    });
    if (m.status === 'running') {              // a still of a run in progress
      if (opts.seconds != null) m.seconds = opts.seconds;
      renderRun(m);
      setComposer();
    }
    return m;
  }
  function indexAfter(events, type, nth) {
    var seen = 0;
    for (var i = 0; i < events.length; i++) {
      if (events[i].ev.type === type && ++seen === nth) return i + 1;
    }
    return events.length;
  }
  function stillRunning(seconds) {
    var ev = DEMO.runs.context;
    setMode('context');
    return feed(Q1, 'context', ev, { upTo: indexAfter(ev, 'step', 1), seconds: seconds });
  }

  var STATES = {
    empty: function () {},
    running: function () { stillRunning(47.3); },
    done: function () { setMode('context'); feed(Q1, 'context', DEMO.runs.context); },
    failed: function () {
      setMode('context');
      var m = feed(Q1, 'context', DEMO.runs.failedQuery);
      m.toolOpen = true; renderTool(m);
      m.steps[0].head.click();
    },
    error: function () {
      DEMO.errorEvents.forEach(function (ev) { feed(Q1, 'context', [{ at: 0, ev: ev }]); });
      setMode('context');
    },
    busy: function () { stillRunning(47.3); toast('An answer is still running', true); },
    timeout: function () { stillRunning(124.2); ui.banner.hidden = false; },
    recorded: function () { setMode('context'); feed(Q1, 'context', DEMO.runs.context, { recorded: true }); },
    data: function () { setMode('context'); feed(Q1, 'context', DEMO.runs.context); setData(true); },
    compareBoth: function () {
      feed(Q1, 'lost', DEMO.runs.lost); feed(Q1, 'context', DEMO.runs.context);
      setMode('context'); setCompare(true);
    },
    compareOne: function () { feed(Q1, 'lost', DEMO.runs.lost); setCompare(true); }
  };

  /* ======================================================================
   * Start
   * ==================================================================== */
  function init() {
    ['top', 'recordedBadge', 'modeSwitch', 'status', 'statusText', 'compareBtn', 'dataBtn', 'themeBtn', 'scroll', 'thread',
      'empty', 'chips', 'toast', 'toastText', 'composer', 'composerBox', 'question', 'sendBtn', 'stopBtn', 'modelName',
      'sampleNote', 'compare', 'compareClose', 'cards', 'dataOverlay', 'dataDialog', 'dataFile', 'dataClose', 'sheetTabs',
      'sheetPanel', 'sheetFoot', 'live', 'playRecordedBtn'].forEach(function (id) { ui[id] = $(id); });
    ui.banner = $('timeoutBanner');

    var params = new URLSearchParams(location.search);
    if (params.get('theme') === 'dark') setTheme('dark');
    if (Number(params.get('cutoff')) > 0) DEMO.config.cutoffSeconds = Number(params.get('cutoff'));

    ui.modelName.textContent = DEMO.config.model;
    syncSample();
    setHealth(DEMO.health);
    setMode(params.get('mode') === 'context' ? 'context' : 'lost');

    DEMO.questions.forEach(function (q) {
      var chip = el('button', 'chip', q);
      chip.type = 'button';
      chip.addEventListener('click', function () { ask(q); });
      ui.chips.appendChild(chip);
    });

    ui.modeSwitch.addEventListener('click', function (e) {
      var b = e.target.closest('.seg__btn');
      if (b) setMode(b.dataset.mode);
    });
    ui.compareBtn.addEventListener('click', function () { setCompare(ui.compare.hidden); });
    ui.compareClose.addEventListener('click', function () { setCompare(false); ui.compareBtn.focus(); });
    ui.dataBtn.addEventListener('click', function () { setData(true); });
    ui.dataClose.addEventListener('click', function () { setData(false); });
    ui.dataOverlay.addEventListener('mousedown', function (e) { if (e.target === ui.dataOverlay) setData(false); });
    ui.themeBtn.addEventListener('click', function () {
      setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    });
    ui.playRecordedBtn.addEventListener('click', playRecorded);
    ui.stopBtn.addEventListener('click', stop);
    ui.composer.addEventListener('submit', function (e) { e.preventDefault(); ask(ui.question.value); });
    ui.question.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(ui.question.value); }
    });
    ui.question.addEventListener('input', autoGrow);
    ui.scroll.addEventListener('scroll', function () {
      state.pinned = ui.scroll.scrollHeight - ui.scroll.scrollTop - ui.scroll.clientHeight < 80;
    });
    document.addEventListener('keydown', onKey);

    setComposer();
    var still = STATES[params.get('state')];
    if (still) still();
    pin();
  }

  // Hooks for the live server wiring.
  window.AssistantUI = {
    DEMO: DEMO,
    handleEvent: function (ev) { handleEvent(state.running, ev); },   // one server event for the run in progress
    setHealth: function (h) { setHealth(h); },
    setWorkbook: function (w) { DEMO.workbook = w; DEMO.sample.workbook = false; syncSample(); if (!ui.dataOverlay.hidden) renderSheet(); },
    setRecorded: function (list) { DEMO.recorded = list || []; DEMO.sample.recorded = false; syncSample(); },   // [{ mode, question, events }]
    setSample: function (part, on) { DEMO.sample[part] = !!on; syncSample(); },                                // 'workbook' | 'answers' | 'recorded'
    playRecorded: playRecorded
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

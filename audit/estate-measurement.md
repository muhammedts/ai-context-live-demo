# Realistic data estate: measurement (13–14 December 2026)

Decision: Tarek, decision card "Realistic data estate". He asked that the difference between Data only
and Data + Context be very obvious in time, tokens and so on, and also: "make sure this is not taking
forever in the demo".

## What changed

- `data\make_demo_data.py` adds 16 data sheets after the four certified ones: INV_HDR_BAK, INV_STG,
  INV_LN, TAX_DTL, SO_HDR, QT_HDR, GL_JRNL, GL_ACCT, AR_AGE, RCPT_UNAPP, CN_TMP, CUST_OLD, PRD,
  FX_RT, DEPT and RGN_MAP. They use their own random stream, so the certified tables and the Q3 sums
  (10,000,000 / 800,000 / 7,600,000) are exactly as before. Short codes only. Currencies are ISO
  numeric codes, so the sample rows do not say "SAR". The leak tests still pass.
- Tempting wrong Q3 figures in the estate:

  | Source | Q3 figure |
  |---|---|
  | SO_HDR orders | 11,570,139 |
  | INV_LN gross with tax | 11,499,994 |
  | INV_STG staging, posted | 10,850,992 |
  | INV_STG staging, all rows | 12,156,741 |
  | GL_JRNL account 4000 net | 9,029,712 |
  | INV_HDR_BAK backup | 6,391,933 |
  | Cash plus unapplied receipts | 8,014,967 |
  | Credit notes plus drafts | 1,331,447 |

- `ctx_rules` gets one line naming the 16 tables as "not certified for reporting (backups, staging,
  drafts, orders, quotes, ledger detail, snapshots)", with no figures and no queries.
  `app\workbook.py` expands only the tables the context sheets document. Mode 2 can still query every
  table.
- Mode 1 keeps its rule: every data table with names, columns, types and three sample rows.
- Settings are unchanged: the same instructions, step limit, `num_ctx` 8192 and `num_predict` 400. The
  largest mode 1 request in these runs was about 4,000 input tokens per step, well inside 8192. RAM:
  31.7 GB total, about 9.6 GB free with the model loaded.

## Size chosen: 16 extra tables

| Pilot (2 pairs, revenue) | Data only total tokens | Data only warm s | Data + Context total tokens | Data + Context warm s |
|---|---|---|---|---|
| 12 extra tables | 7,222 (answered from orders, 10.1M) | 48.0 | 2,964 | 37.4 |
| 16 extra tables | 7,979 (8.76M, wrong period) | 34.6 | 3,007 | 38.5 |

Once the prompt is cached, warm time hardly depends on the prompt size: Ollama's prompt cache serves
the schema. More tables add tokens, not seconds. 16 is within the 15–20 the decision card asked for,
and every warm run stays far below 120 s.

## Results (warm, alternating order, `tests\step2_runs.py`)

Logs: `audit\estate-runs-revenue.md` and `audit\estate-runs-cash-credit.md`.
`tests\check_run_logs.py`: 32 of 32 logs match the raw Ollama token fields.

| Question | Mode | Correct | Median total tokens | Median new tokens | Median seconds | Median steps |
|---|---|---|---|---|---|---|
| Revenue | Data + Context | **10 of 10** | **3,007** | 389 | 38.0 | 2 |
| Revenue | Data only | 0 of 10 | 3,956 | 102 | 18.2 | 1 |
| Cash | Data + Context | **3 of 3** | **2,894** | 272 | **26.2** | 2 |
| Cash | Data only | 0 of 3 | 8,126 | 414 | 47.2 | 2 |
| Credit notes | Data + Context | **3 of 3** | **2,899** | 275 | **27.1** | 2 |
| Credit notes | Data only | 0 of 3 | 8,027 | 313 | 38.0 | 2 |

No run exceeded the 120 s cutoff. What Data only answered (observations; nothing tells it to be wrong):

- **Revenue:** "Period: 2026-07-15 to 2026-10-14 … I queried the INV_HDR table to sum the amounts …
  The result is 378,985,000." It ran **no query** (one step). The number and the claim are made up.
  It is fast because it never touches the data.
- **Cash:** the sum for "October 1, 2025 to March 31, 2026". The wrong period, 2.8× the tokens and 1.8× the time.
- **Credit notes:** 684,508 for "October 2025 to …". The wrong period, 2.8× the tokens and 1.4× the time.

## Cold times (model unloaded from Ollama before each run: model load included)

| Question | Data only | Data + Context |
|---|---|---|
| Revenue | stopped at the 120 s read timeout (no first reply) | 83.2 s, correct |
| Cash | stopped at the 120 s read timeout (no first reply) | 68.5 s, correct |

Cold, Data only must load the model and read the roughly 3,800-token schema on the CPU before its
first word, which takes more than 120 s on this laptop. On stage, `run_demo` warms the model and both
prompts, so this cold path is not what the room sees. Earlier pilots with the model already loaded
but the Data only prompt not yet cached took 81–159 s for its first question.

## For Tarek

- **Obvious in tokens:** 2.8× on cash and credit notes, 1.3× on revenue, where Data only skips the
  query altogether.
- **Obvious in the answer:** Data + Context 16/16 right, Data only 0/16, including a made-up
  "I queried" on revenue.
- **Time:** warm, Data only is slower on cash (47 vs 26 s) and credit notes (38 vs 27 s), but faster
  on revenue (18 vs 38 s) because it invents the answer without querying. A clear time gap on every
  question would mean not warming the Data only prompt (each first question 80–160 s, sometimes over
  the cutoff). That is Tarek's call. Until he decides, run_demo keeps warming both prompts.
